"""Extension 01: activate a policy snapshot while the system runs (no code change, no restart).

activate():
  1. check the four files together (snapshot.check_files). Any problem -> REJECTED, logged with row and cause,
     the previous version stays active, nothing else changes.
  2. the same files again -> ALREADY_ACTIVE (no second work order, no case touched). Same version name with other
     content, or an older version -> refused.
  3. ONE database transaction: save the version (ACTIVE, the old one SUPERSEDED), add/update the departments and
     categories, re-evaluate every OPEN case (same ID, original date, history kept), audit, work orders.
  4. after commit: send the rules to OPA (data.live_policy). A 30-second job re-sends them, so a restarted OPA
     never keeps old rules.

Re-evaluating an open case (RESOLVED / CLOSED are never touched):
  department + SLA from the active rules; due = original submission + effective SLA (also when already overdue);
  new owner = the new department's duty officer; review added by a local rule; protections only ever added;
  missing / invalid answers re-checked with the ACTIVE field definitions and requested from the citizen once.
  A row in grievance_policy_changes (unique per case + version) makes a repeated activation a no-op.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.action import routing
from app.agents.policy import opa_client
from app.config import get_settings
from app.core.talukas import TALUKAS
from app.core.unit_of_work import UnitOfWork
from app.database.models import (
    Alert,
    Category,
    Department,
    Grievance,
    GrievancePolicyChange,
    PolicyImportLog,
    PolicyVersion,
)
from app.policy_updates import snapshot as ps
from app.security import encryption

log = logging.getLogger(__name__)
FINISHED = ("RESOLVED", "CLOSED")
# A4: when a new rule ADDS an officer review, these cases move to HUMAN_REVIEW (normal status-change path);
# a case already IN_PROGRESS keeps its work and the department gets an alert instead (team decision, 30 Dec)
MOVE_TO_REVIEW = ("ROUTED", "ASSIGNED", "REOPENED")
_cache: dict[str, ps.Snapshot] = {}  # version -> snapshot (a version never changes once saved)


@dataclass
class Outcome:
    outcome: str                      # ACTIVATED / REJECTED / ALREADY_ACTIVE / CHECKED
    version: str
    active_version: str
    problems: list[dict] = field(default_factory=list)
    summary: dict = field(default_factory=dict)
    changes: list[dict] = field(default_factory=list)


def _num(version: str) -> int:
    return int(version[1:])


# ------------------------------------------------------------------ the active snapshot
async def ensure_v1(db: AsyncSession) -> None:
    """V1 = the official dataset as loaded. Saved once, before any update, so it can always be shown."""
    if await db.scalar(select(PolicyVersion.version).limit(1)):
        return
    cats = list((await db.scalars(select(Category).order_by(Category.category_id))).all())
    deps = list((await db.scalars(select(Department).order_by(Department.department_id))).all())
    snap = ps.original_snapshot(cats, deps)
    async with UnitOfWork(db):
        await db.execute(insert(PolicyVersion).values(
            version="V1", status="ACTIVE", digest="original", file_digests={}, snapshot=snap.to_json(),
            summary={"categories": len(snap.categories), "departments": len(snap.departments), "rules": 0,
                     "fields": 0}, activated_by="dataset").on_conflict_do_nothing())


async def active(db: AsyncSession) -> ps.Snapshot:
    await ensure_v1(db)
    row = await db.scalar(select(PolicyVersion).where(PolicyVersion.status == "ACTIVE"))
    if row.version not in _cache:
        _cache[row.version] = ps.Snapshot.from_json(row.snapshot)
    return _cache[row.version]


async def original(db: AsyncSession) -> ps.Snapshot:
    await ensure_v1(db)
    row = await db.get(PolicyVersion, "V1")
    return ps.Snapshot.from_json(row.snapshot)


# ------------------------------------------------------------------ OPA
def opa_data(snap: ps.Snapshot) -> dict:
    """data.live_policy: the same field names route.rego already reads from data.categories."""
    return {
        "version": snap.version,
        "categories": {cid: {"responsible_department_id": c["department_id"], "sla_days": c["sla_days"],
                             "sensitive": c["sensitive"], "identity_hiding": c["identity_hiding"],
                             "auto_resolution_allowed": c["auto_resolution_allowed"],
                             "default_priority": c["default_priority"]} for cid, c in snap.categories.items()},
        "rules": {f"{c}|{t}": r for (c, t), r in snap.rules.items()},
    }


async def push_to_opa(db: AsyncSession) -> bool:
    return await opa_client.put_data("live_policy", opa_data(await active(db)))


# ------------------------------------------------------------------ activation
async def activate(db: AsyncSession, version: str, files: dict[str, bytes], actor: str,
                   *, dry_run: bool = False) -> Outcome:
    current = await active(db)
    try:
        snap = ps.check_files(version, files, set(TALUKAS), await original(db))
    except ps.PolicyRejected as exc:
        problems = [{"file": p.file, "row": p.row, "column": p.column, "cause": p.cause} for p in exc.problems]
        await _log(db, version, None, "REJECTED", problems, {}, actor)
        return Outcome("REJECTED", version, current.version, problems=problems)

    same = await db.get(PolicyVersion, version)
    if same is not None:
        if same.digest == snap.digest:
            await _log(db, version, snap.digest, "ALREADY_ACTIVE" if same.status == "ACTIVE" else "ALREADY_APPLIED",
                       [], {}, actor)
            return Outcome("ALREADY_ACTIVE", version, current.version,
                           summary={"note": f"{version} was already applied; nothing was changed again"})
        problem = [{"file": "(version)", "row": None, "column": None,
                    "cause": f"{version} was already applied with different files; give the new set a new version"}]
        await _log(db, version, snap.digest, "REJECTED", problem, {}, actor)
        return Outcome("REJECTED", version, current.version, problems=problem)
    if _num(version) <= _num(current.version):
        problem = [{"file": "(version)", "row": None, "column": None,
                    "cause": f"{version} is older than the active {current.version}; updates are applied in order"}]
        await _log(db, version, snap.digest, "REJECTED", problem, {}, actor)
        return Outcome("REJECTED", version, current.version, problems=problem)

    if dry_run:
        changes = await _reevaluate(db, snap, write=False)
        await db.rollback()
        summary = _summary(current, snap, changes)
        await _log(db, version, snap.digest, "CHECKED", [], summary, actor)
        return Outcome("CHECKED", version, current.version, summary=summary, changes=changes[:50])

    async with UnitOfWork(db) as uow:
        await db.execute(text("SELECT pg_advisory_xact_lock(7311)"))  # one activation at a time
        await db.execute(text("UPDATE policy_versions SET status = 'SUPERSEDED' WHERE status = 'ACTIVE'"))
        await _write_reference(db, snap)
        changes = await _reevaluate(db, snap, write=True, uow=uow)
        summary = _summary(current, snap, changes)
        db.add(PolicyVersion(version=version, status="ACTIVE", digest=snap.digest, file_digests=snap.file_digests,
                             snapshot=snap.to_json(), summary=summary, activated_by=actor))
        db.add(PolicyImportLog(version=version, digest=snap.digest, outcome="ACTIVATED", problems=[],
                               summary=summary, actor=actor))
        await uow.audit(actor_type="HUMAN", actor_id=actor, action="POLICY_ACTIVATED", record_type="policy",
                        record_id=version, policy_version=version,
                        summary=f"Policy {version} activated (was {current.version}): "
                                f"{summary['cases_changed']} open case(s) re-evaluated")
    _cache[version] = snap
    if not await push_to_opa(db):
        log.warning("policy %s saved; OPA will receive it on the next 30-second sync", version)
    await _send_to_review(db, version, changes)
    return Outcome("ACTIVATED", version, version, summary=summary, changes=changes[:50])


def review_added(change: dict) -> bool:
    """The new rules ask for an officer review that the case did not need before."""
    return bool(change["after"].get("review_required")) and not change["before"].get("review_required")


async def _send_to_review(db: AsyncSession, version: str, changes: list[dict]) -> None:
    """A4: after the update is saved, each case that newly needs a review goes to HUMAN_REVIEW through the normal
    status-change path (OPA check, status history, audit, events), once. IN_PROGRESS: work continues, the
    department is alerted. A case whose status changed meanwhile is skipped (the rule is still on the case)."""
    from app.core import state_machine as sm  # imported here: the state machine imports the policy agent

    for c in (c for c in changes if review_added(c)):
        gid, reasons = c["grievance_id"], list(c["after"].get("review_reasons") or [])
        try:
            if c["status"] in MOVE_TO_REVIEW:
                await sm.transition(db, gid, sm.Status.HUMAN_REVIEW, sm.Actor(role="AI_SYSTEM", id="policy-update"),
                                    reason=f"Policy {version}: an officer must review this case "
                                           f"({', '.join(reasons) or 'local rule'})",
                                    ai=sm.AiContext(agent="policy-update"))
            elif c["status"] == "IN_PROGRESS":
                await _alert_review(db, version, gid, reasons)
        except (sm.TransitionDenied, sm.VersionConflict, sm.NotFound) as exc:
            log.info("policy %s: %s not moved to review (%s)", version, gid, type(exc).__name__)
            await db.rollback()


async def _alert_review(db: AsyncSession, version: str, gid: str, reasons: list[str]) -> None:
    async with UnitOfWork(db) as uow:
        g = await db.get(Grievance, gid)
        if g is None or g.status != "IN_PROGRESS":
            return
        await db.execute(insert(Alert).values(
            grievance_id=gid, kind="POLICY_REVIEW", level=_num(version),
            audience="SENSITIVE_OFFICER" if g.sensitive else "DEPARTMENT", department_id=g.department_id,
            message=(f"{gid}: policy {version} now asks an officer to review this case. Work can continue; "
                     "please review it." if not g.sensitive else
                     f"Sensitive ticket {gid}: policy {version} asks for a review. Open it in the restricted queue."),
            district_id=g.district_id).on_conflict_do_nothing(constraint="uq_alert_once"))
        await uow.audit(actor_type="SYSTEM", actor_id="policy-update", action="POLICY_REVIEW_ALERTED",
                        record_type="grievance", record_id=gid, policy_version=version, rule_ids=reasons,
                        summary=f"Policy {version} asks for an officer review; the case is IN_PROGRESS, so the "
                                "work continues and the department was alerted.")


async def _log(db, version, digest, outcome, problems, summary, actor) -> None:
    async with UnitOfWork(db):
        db.add(PolicyImportLog(version=version[:20], digest=digest, outcome=outcome, problems=problems,
                               summary=summary, actor=actor))


def _summary(old: ps.Snapshot, new: ps.Snapshot, changes: list[dict]) -> dict:
    moved = sum(1 for c in changes if c["before"]["department_id"] != c["after"]["department_id"])
    return {
        "from": old.version, "categories": len(new.categories), "departments": len(new.departments),
        "rules": len(new.rules), "fields": len(new.fields),
        "new_categories": sorted(set(new.categories) - set(old.categories)),
        "new_departments": sorted(set(new.departments) - set(old.departments)),
        "new_fields": sorted(set(new.fields) - set(old.fields)),
        "cases_changed": len(changes), "cases_moved": moved,
        "cases_need_info": sum(1 for c in changes if c["after"]["missing_fields"] or c["after"]["invalid_fields"]),
        "cases_to_review": sum(1 for c in changes if review_added(c)),
    }


async def _write_reference(db: AsyncSession, snap: ps.Snapshot) -> None:
    """The base tables follow the active version (new IDs are added; original columns updated)."""
    for did, d in snap.departments.items():
        row = d.get("row", {})
        values = {"department_id": did, "department_name": d["name"], "service_scope": row.get("service_scope", ""),
                  "jurisdiction_type": row.get("jurisdiction_type", ""),
                  "jurisdiction_mapping": row.get("jurisdiction_mapping", ""),
                  "contact_email_demo": row.get("contact_email_demo", ""),
                  "contact_channel": row.get("contact_channel", ""), "mock_webhook_id": d.get("webhook", ""),
                  "is_real_contact": row.get("is_real_contact") == "True", "notes": row.get("notes", "")}
        stmt = insert(Department).values(values)
        await db.execute(stmt.on_conflict_do_update(index_elements=["department_id"],
                                                    set_={k: stmt.excluded[k] for k in values if k != "department_id"}))
    for cid, c in snap.categories.items():
        values = {"category_id": cid, "category": c["category"], "subcategory": c["subcategory"],
                  "responsible_department_id": c["department_id"],
                  "responsible_department": snap.departments[c["department_id"]]["name"],
                  "default_assignee": c["default_assignee"], "sla_days": c["sla_days"], "sensitive": c["sensitive"],
                  "identity_hiding": c["identity_hiding"], "default_priority": c["default_priority"],
                  "auto_resolution_allowed": c["auto_resolution_allowed"], "policy_note": c["policy_note"]}
        stmt = insert(Category).values(values)
        await db.execute(stmt.on_conflict_do_update(index_elements=["category_id"],
                                                    set_={k: stmt.excluded[k] for k in values if k != "category_id"}))


def _state(g: Grievance) -> dict:
    return {"department_id": g.department_id, "sla_due_at": g.sla_due_at.isoformat() if g.sla_due_at else None,
            "review_required": g.review_required, "review_reasons": list(g.review_reasons or []),
            "missing_fields": list(g.missing_fields or []), "invalid_fields": list(g.invalid_fields or []),
            "evidence_mode": g.evidence_mode, "escalation_hours": g.escalation_hours,
            "assigned_to": str(g.assigned_to) if g.assigned_to else None}


def apply_rules(g: Grievance, snap: ps.Snapshot, submitted=None) -> ps.Effective | None:
    """Set the policy-derived fields of one case from a snapshot (no I/O). Used for new and open cases.
    submitted: the original submission time (default: the case's created_at); due = submitted + effective SLA."""
    eff = ps.effective(snap, g.category_id, g.taluka)
    if eff is None:
        return None
    g.department_id = eff.department_id
    g.sla_due_at = ps.due_date(submitted or g.created_at, eff.sla_days)
    g.review_required = eff.review_required
    g.review_reasons = list(eff.review_reasons)
    cat = snap.categories[g.category_id]
    g.sensitive = bool(g.sensitive or cat["sensitive"])            # protections are only ever added
    g.identity_hiding = bool(g.identity_hiding or cat["identity_hiding"])
    missing, invalid = ps.check_answers(snap, eff.required_fields, dict(g.answers or {}))
    g.missing_fields, g.invalid_fields = missing, invalid
    g.evidence_mode = eff.evidence_mode
    g.escalation_hours = list(eff.escalation_hours)
    g.policy_version_applied = snap.version
    return eff


async def _reevaluate(db: AsyncSession, snap: ps.Snapshot, *, write: bool, uow: UnitOfWork | None = None) -> list[dict]:
    rows = (await db.scalars(select(Grievance).where(Grievance.status.notin_(FINISHED))
                             .order_by(Grievance.created_at).with_for_update())).all()
    changes = []
    with db.no_autoflush:  # a dry run must never write; a real run writes everything at the final commit
        for g in rows:
            change = await _reevaluate_one(db, g, snap, write=write, uow=uow)
            if change:
                changes.append(change)
    return changes


async def _reevaluate_one(db: AsyncSession, g: Grievance, snap: ps.Snapshot, *, write: bool,
                          uow: UnitOfWork | None) -> dict | None:
    if g.policy_version_applied == snap.version:
        return None
    before = _state(g)
    old_dept = g.department_id
    if apply_rules(g, snap) is None:
        return None
    if g.department_id != old_dept and g.status in ("ASSIGNED", "IN_PROGRESS", "REOPENED"):
        officer = await routing.duty_officer(db, g.department_id)  # the matched department's duty officer
        g.assigned_to = officer.id if officer else None
    after = _state(g)
    if after == before:
        return None
    change = {"grievance_id": g.grievance_id, "status": g.status, "before": before, "after": after}
    if not write:
        return change
    g.version += 1
    await db.execute(insert(GrievancePolicyChange).values(grievance_id=g.grievance_id, version=snap.version,
                                                          before=before, after=after)
                     .on_conflict_do_nothing(constraint="uq_grievance_policy_change"))
    await uow.audit(actor_type="SYSTEM", actor_id="policy-update", action="POLICY_REEVALUATED",
                    record_type="grievance", record_id=g.grievance_id, policy_version=snap.version,
                    rule_ids=list(g.review_reasons or []),
                    summary=f"Policy {snap.version}: department {before['department_id']} -> "
                            f"{after['department_id']}, due {before['sla_due_at']} -> {after['sla_due_at']}"
                            + (f", needs {', '.join(after['missing_fields'] + after['invalid_fields'])}"
                               if after["missing_fields"] or after["invalid_fields"] else ""))
    if before["department_id"] != after["department_id"]:  # one work order per case per version
        uow.outbox("grievance.reassigned", g.grievance_id,
                   {"grievance_id": g.grievance_id, "from_department": before["department_id"],
                    "department_id": after["department_id"], "policy_version": snap.version,
                    "version": g.version},
                   idempotency_key=f"{g.grievance_id}:policy:{snap.version}:reassigned")
    need = after["missing_fields"] + after["invalid_fields"]
    if need and g.citizen_id and need != before["missing_fields"] + before["invalid_fields"]:
        values = {"gid": g.grievance_id, "fields": ", ".join(snap.fields[f]["prompt"] for f in need
                                                              if f in snap.fields),
                  "link": f"{get_settings().public_base_url.rstrip('/')}/citizen"}
        uow.outbox("notify.citizen", g.grievance_id, {
            "citizen_id": str(g.citizen_id), "template": "more_info", "language": g.language,
            "values_enc": encryption.encrypt(json.dumps(values)), "includes_details": False,
        }, idempotency_key=f"{g.grievance_id}:policy:{snap.version}:more-info")
    return change


async def reapply_reference() -> None:
    """Start-up step (after the CSV loader, which rewrites the original rows): bring the base tables back to the
    active version, so a restart never silently returns to V1."""
    from app.database.connection import dispose_engine, get_sessionmaker
    try:
        async with get_sessionmaker()() as db:
            snap = await active(db)
            if snap.version != "V1":
                async with UnitOfWork(db):
                    await _write_reference(db, snap)
                print(f"Active policy {snap.version} re-applied to the reference tables")
    finally:
        await dispose_engine()


if __name__ == "__main__":
    import asyncio
    asyncio.run(reapply_reference())
