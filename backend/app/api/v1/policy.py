"""Extension 01: live policy updates.

GET  /policy               active version, versions, version log (supervisor / admin)
POST /policy/activate      check (dry_run) or activate one complete update: version + the four files (admin only)
GET  /policy/questions     the intake questions the ACTIVE policy asks for a category (+ taluka); public, no data
GET  /policy/cases/{id}    what each policy version changed on one case (staff who may open the case)
"""
from __future__ import annotations

import base64
import binascii
import csv
import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.agents.policy import service as access_policy
from app.core import state_machine as sm
from app.core.talukas import TALUKAS
from app.database.models import Grievance, GrievancePolicyChange, PolicyImportLog, PolicyVersion, StaffUser
from app.dependencies import DbSession, require_roles
from app.policy_updates import service as policy_updates
from app.policy_updates import snapshot as ps
from app.services import grievance_service as svc

router = APIRouter(prefix="/policy", tags=["live policy"])
MAX_FILE_BYTES = 1_000_000  # the supplied files are 2-30 kB each


class Activation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str = Field(pattern=r"^V[0-9]{1,3}$")
    files: dict[str, str] = Field(description="file name -> base64 of the exact file bytes (all four files)")
    dry_run: bool = False


MAX_CASES_BYTES = 3_000_000  # policy_cases.csv is about 1.3 MB (8,000 rows)
MAX_CASE_ROWS = 20_000
CASE_COLUMNS = {"test_id", "category_id", "taluka", "answers_json"}


class CaseTest(BaseModel):
    """Run policy_cases.csv through the rules. TEST data only: nothing is saved as rules, complaints or history."""
    model_config = ConfigDict(extra="forbid")
    cases: str = Field(description="base64 of policy_cases.csv")
    version: str | None = Field(default=None, pattern=r"^V[0-9]{1,3}$")
    files: dict[str, str] = Field(default_factory=dict, description="optional: the four rule files to test instead "
                                                                    "of the active rules (base64, not activated)")


def _b64(name: str, b64: str, limit: int) -> bytes:
    try:
        raw = base64.b64decode(b64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(422, f"{name}: not valid base64") from None
    if len(raw) > limit:
        raise HTTPException(413, f"{name}: larger than {limit // 1000} kB")
    return raw


def count_cases(snap: ps.Snapshot, v1: ps.Snapshot, raw: bytes) -> dict:
    """Same checks as scripts/policy_batch_check.py, per row: effective department, review, missing / invalid
    answers. Pure function: no database, no model calls. Row problems never quote the complaint text."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(422, "policy_cases.csv: the file is not UTF-8 text") from None
    reader = csv.DictReader(text.splitlines())
    missing_cols = CASE_COLUMNS - set(reader.fieldnames or [])
    if missing_cols:
        raise HTTPException(422, f"policy_cases.csv: missing column(s): {', '.join(sorted(missing_cols))}")
    c = {"total": 0, "department_changed": 0, "review_needed": 0, "details_needed": 0, "identity_protected": 0,
         "skipped": 0}
    problems: list[dict] = []
    for i, r in enumerate(reader, start=2):
        if c["total"] + c["skipped"] >= MAX_CASE_ROWS:
            raise HTTPException(413, f"policy_cases.csv: more than {MAX_CASE_ROWS} rows")
        eff = ps.effective(snap, r.get("category_id") or "", r.get("taluka") or None)
        try:
            answers = json.loads(r.get("answers_json") or "{}")
        except ValueError:
            answers = None
        if eff is None or not isinstance(answers, dict):
            c["skipped"] += 1
            if len(problems) < 5:
                problems.append({"row": i, "cause": "unknown category" if eff is None else "answers_json is not valid"})
            continue
        missing, invalid = ps.check_answers(snap, eff.required_fields, answers)
        c["total"] += 1
        c["department_changed"] += eff.department_id != v1.categories.get(r["category_id"], {}).get("department_id")
        c["review_needed"] += bool(eff.review_required)
        c["details_needed"] += bool(missing or invalid)
        c["identity_protected"] += bool(eff.identity_protected)
    return {**c, "problems": problems}


async def _names(db, ids: set[str]) -> dict[str, str]:
    import uuid
    good = []
    for i in ids:
        try:
            good.append(uuid.UUID(i))
        except (ValueError, TypeError):
            continue
    rows = (await db.execute(select(StaffUser.id, StaffUser.username).where(StaffUser.id.in_(good)))).all()
    return {str(r[0]): r[1] for r in rows}


@router.get("")
async def overview(db: DbSession, _: Annotated[dict, Depends(require_roles("SUPERVISOR", "ADMIN"))]):
    snap = await policy_updates.active(db)
    versions = (await db.scalars(select(PolicyVersion).order_by(PolicyVersion.activated_at))).all()
    log = (await db.scalars(select(PolicyImportLog).order_by(PolicyImportLog.id.desc()).limit(40))).all()
    who = await _names(db, {v.activated_by or "" for v in versions} | {entry.actor or "" for entry in log})
    return {
        "active": snap.version,
        "fields": snap.fields,
        "versions": [{"version": v.version, "status": v.status, "activated_at": v.activated_at,
                      "activated_by": who.get(v.activated_by or "", v.activated_by), "summary": v.summary}
                     for v in versions],
        "log": [{"version": e.version, "outcome": e.outcome, "problems": e.problems, "summary": e.summary,
                 "actor": who.get(e.actor or "", e.actor), "at": e.at} for e in log],
    }


@router.post("/activate")
async def activate(body: Activation, db: DbSession, user: Annotated[dict, Depends(require_roles("ADMIN"))]):
    files: dict[str, bytes] = {}
    for name, b64 in body.files.items():
        if name not in ps.FILES:
            if name == "policy_cases.csv":
                continue  # test data: never imported as policy or history
            raise HTTPException(422, f"Unexpected file '{name[:60]}'. Send: {', '.join(ps.FILES)}")
        try:
            raw = base64.b64decode(b64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, f"{name}: not valid base64") from None
        if len(raw) > MAX_FILE_BYTES:
            raise HTTPException(413, f"{name}: larger than {MAX_FILE_BYTES // 1000} kB")
        files[name] = raw
    out = await policy_updates.activate(db, body.version, files, user["sub"], dry_run=body.dry_run)
    return {"outcome": out.outcome, "version": out.version, "active_version": out.active_version,
            "problems": out.problems, "summary": out.summary, "changes": out.changes}


@router.post("/test-cases")
async def test_cases(body: CaseTest, db: DbSession, _: Annotated[dict, Depends(require_roles("ADMIN"))]):
    """Read-only: counts what the rules would do to each test row. Never activates, never writes."""
    raw = _b64("policy_cases.csv", body.cases, MAX_CASES_BYTES)
    v1 = await policy_updates.original(db)
    if body.files:
        unknown = set(body.files) - set(ps.FILES)
        if unknown:
            raise HTTPException(422, f"Unexpected file '{sorted(unknown)[0][:60]}'. Send: {', '.join(ps.FILES)}")
        files = {n: _b64(n, b, MAX_FILE_BYTES) for n, b in body.files.items()}
        try:
            snap = ps.check_files(body.version or "V0", files, set(TALUKAS), v1)
        except ps.PolicyRejected as e:
            return {"rules": body.version, "rejected": True,
                    "problems": [{"file": p.file, "row": p.row, "column": p.column, "cause": p.cause}
                                 for p in e.problems]}
        label = f"{body.version} (not activated)" if body.version else "picked files (not activated)"
    else:
        snap = await policy_updates.active(db)
        label = snap.version
    return {"rules": label, "rejected": False, **count_cases(snap, v1, raw)}


@router.get("/questions")
async def questions(db: DbSession, category_id: Annotated[str, Query(pattern=r"^C[0-9]{3}$")],
                    taluka: Annotated[str | None, Query(max_length=40)] = None):
    snap = await policy_updates.active(db)
    eff = ps.effective(snap, category_id, taluka)
    if eff is None:
        raise HTTPException(404, "Unknown category")
    return {"version": snap.version, "questions": [{"field_id": f, **snap.fields[f]} for f in eff.required_fields
                                                   if f in snap.fields]}


@router.get("/cases/{grievance_id}")
async def case_changes(grievance_id: str, db: DbSession,
                       user: Annotated[dict, Depends(require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR",
                                                                   "ADMIN"))]):
    g = await db.get(Grievance, grievance_id)
    if g is None:
        raise HTTPException(404, "Not found")
    view = await access_policy.view_level(svc.staff_actor(user).as_opa(), sm.ticket_for_opa(g))  # as the case page
    if view.outcome not in ("FULL", "MASKED_IDENTITY", "TICKET_ONLY"):
        raise HTTPException(404, "Not found")  # same answer as "not allowed"
    rows = (await db.scalars(select(GrievancePolicyChange).where(GrievancePolicyChange.grievance_id == grievance_id)
                             .order_by(GrievancePolicyChange.at))).all()
    content = view.outcome in ("FULL", "MASKED_IDENTITY")
    snap = await policy_updates.active(db)
    return {
        "policy_version": g.policy_version_applied, "review_required": g.review_required,
        "review_reasons": g.review_reasons, "missing_fields": g.missing_fields, "invalid_fields": g.invalid_fields,
        "questions": {f: snap.fields[f]["prompt"] for f in (g.missing_fields or []) + (g.invalid_fields or [])
                      if f in snap.fields},
        "answers": g.answers if content else None,  # answers are complaint content: full view only
        "evidence_mode": g.evidence_mode, "escalation_hours": g.escalation_hours,
        "changes": [{"version": r.version, "at": r.at,
                     "before": {k: v for k, v in r.before.items() if k != "assigned_to"},
                     "after": {k: v for k, v in r.after.items() if k != "assigned_to"}} for r in rows],
    }
