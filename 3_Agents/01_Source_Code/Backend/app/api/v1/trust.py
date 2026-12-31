"""Trust & Scale Centre (plan section 14): five buttons judges can press. None of them needs the laptop GPU.

    1. Verify audit log    GET  /trust/audit/verify     hash chain + Ed25519 checkpoints
    2. ASVS checklist      GET  /trust/asvs             OWASP ASVS 5.0 L2, chapter by chapter, with proof files
    3. Scan reports        GET  /trust/scans            latest security scan summary (CI / scripts)
    4. Live load test      GET  /trust/load-test        latest Locust run; POST stores a new run (supervisor)
    5. Failure test        POST /trust/failure-test     GPU off / every model off / OPA down -> still safe
"""
import json
import time
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.agents.intake import prompts
from app.agents.intake import service as intake_service
from app.agents.policy import opa_client
from app.agents.policy import service as policy
from app.core import audit_chain
from app.core.unit_of_work import UnitOfWork
from app.dependencies import DbSession, require_roles
from app.security import signing_keys
from app.services import inference_gateway
from app.services.worker_hub import hub

router = APIRouter(prefix="/trust", tags=["trust & scale centre"])
STAFF = require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR", "ADMIN")
LEADS = require_roles("SUPERVISOR", "ADMIN")
DATA = Path(__file__).resolve().parents[2] / "trust_data"
LOAD_KEY = "trust_load_test_latest"


# ---------------- 1. audit log ----------------
@router.get("/audit/verify")
async def verify_audit(db: DbSession, _: Annotated[dict, Depends(STAFF)]):
    """Recompute the whole hash chain and check every Ed25519-signed checkpoint."""
    r = await audit_chain.verify(db)
    return {
        "ok": r.ok, "message": "All records untouched" if r.ok else f"Record #{r.first_bad_record} tampered",
        "rows_checked": r.rows_checked, "checkpoints_checked": r.checkpoints_checked,
        "first_bad_record": r.first_bad_record, "problem": r.problem, "public_key": signing_keys.public_key_b64(),
    }


@router.post("/audit/checkpoint")
async def checkpoint_now(db: DbSession, _: Annotated[dict, Depends(LEADS)]):
    async with UnitOfWork(db):
        cp = await audit_chain.create_checkpoint(db)
    return {"created": cp is not None, "last_audit_id": cp.last_audit_id if cp else None}


# ---------------- 2. ASVS checklist ----------------
@router.get("/asvs")
async def asvs(_: Annotated[dict, Depends(STAFF)]):
    doc = json.loads((DATA / "asvs_l2.json").read_text(encoding="utf-8"))
    counts: dict[str, int] = {}
    for ch in doc["chapters"]:
        counts[ch["status"]] = counts.get(ch["status"], 0) + 1
    return {**doc, "summary": counts}


# ---------------- 3. scan reports ----------------
@router.get("/scans")
async def scans(_: Annotated[dict, Depends(STAFF)]):
    path = DATA / "scans.json"
    if not path.exists():
        return {"available": False, "message": "No scan report yet (run scripts/run_security_scans.py or CI)"}
    return {"available": True, **json.loads(path.read_text(encoding="utf-8"))}


# ---------------- 4. load test ----------------
class LoadTestResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: str = Field("locust", max_length=20)
    target: str = Field(max_length=200)
    users: int = Field(ge=1, le=100_000)
    duration_s: int = Field(ge=1, le=86_400)
    requests: int = Field(ge=0)
    failures: int = Field(ge=0)
    rps: float = Field(ge=0)
    p50_ms: float = Field(ge=0)
    p95_ms: float = Field(ge=0)
    endpoints: list[dict] = Field(default_factory=list, max_length=50)


@router.get("/load-test")
async def load_test_latest(db: DbSession, _: Annotated[dict, Depends(STAFF)]):
    value = await db.scalar(text("SELECT value FROM app_settings WHERE key = :k"), {"k": LOAD_KEY})
    return value or {"available": False, "message": "No load test stored yet (scripts/load_test/run.sh)"}


@router.post("/load-test", status_code=201)
async def load_test_store(body: LoadTestResult, db: DbSession, user: Annotated[dict, Depends(LEADS)]):
    value = {"available": True, **body.model_dump(), "stored_by": user["sub"], "stored_at": int(time.time())}
    async with UnitOfWork(db) as uow:
        await db.execute(text("INSERT INTO app_settings (key, value, updated_at) VALUES (:k, CAST(:v AS jsonb), now()) "
                              "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()"),
                         {"k": LOAD_KEY, "v": json.dumps(value)})
        await uow.audit(actor_type="HUMAN", actor_id=user["sub"], action="LOAD_TEST_STORED", record_type="app_setting",
                        record_id=LOAD_KEY, summary=f"{body.users} users, p95 {body.p95_ms:.0f} ms, "
                                                    f"{body.failures} failures of {body.requests}")
    return value


# ---------------- 5. failure test ----------------
SAMPLE = "Street light not working for a week near the bus stand in Degloor; the road is dark at night."


async def _draft_once(db) -> dict:
    ref = await intake_service.load_reference(db)
    started = time.perf_counter()
    try:
        answer = await inference_gateway.generate_json(ref["system"], prompts.user_message(SAMPLE, "en"),
                                                       ref["schema"])
        return {"answered_by": answer.endpoint, "model": answer.model,
                "ms": int((time.perf_counter() - started) * 1000), "category": answer.data.get("category_id")}
    except inference_gateway.InferenceUnavailable:
        return {"answered_by": None, "ms": int((time.perf_counter() - started) * 1000)}


@router.post("/failure-test")
async def failure_test(db: DbSession, user: Annotated[dict, Depends(LEADS)]):
    """Each scenario switches a path off for THIS request only (contextvars); real citizens are not affected.
    Nothing is saved except one audit row describing the test."""
    results = []

    t = inference_gateway.simulate_gpu_off.set(True)
    try:
        r = await _draft_once(db)
    finally:
        inference_gateway.simulate_gpu_off.reset(t)
    results.append({"scenario": "Laptop GPU worker switched off", "expected": "CPU backup on the server answers",
                    "observed": r,
                    "passed": r["answered_by"] is not None and not str(r["answered_by"]).startswith("gpu")})

    t = inference_gateway.simulate_all_off.set(True)
    try:
        r = await _draft_once(db)
        gate = await policy.route("C009", 0.0, [])  # what a fallback draft (confidence 0) gets from OPA
    finally:
        inference_gateway.simulate_all_off.reset(t)
    results.append({"scenario": "Every AI model offline", "expected": "no AI answer; case goes to HUMAN_REVIEW",
                    "observed": {**r, "policy_outcome": gate.outcome, "rules": gate.reasons},
                    "passed": r["answered_by"] is None and gate.outcome == "HUMAN_REVIEW"})

    t = opa_client.simulate_down.set(True)
    try:
        gate = await policy.route("C009", 0.99, [])
        allowed = await policy.can_transition({"role": "AI_SYSTEM"}, {"category_id": "C009", "sensitive": False},
                                              "CLOSED")
    finally:
        opa_client.simulate_down.reset(t)
    results.append({"scenario": "Policy engine (OPA) down", "expected": "fail closed: HUMAN_REVIEW, changes refused",
                    "observed": {"route": gate.outcome, "route_rules": gate.reasons,
                                 "status_change": allowed.outcome},
                    "passed": gate.outcome == "HUMAN_REVIEW" and allowed.outcome is not True})

    live = {"gpu_worker_online": any(w["online"] and not w.get("backup") for w in hub.status()),
            "cpu_backup": (await inference_gateway.backup_status())["ready"]}
    passed = all(x["passed"] for x in results)
    async with UnitOfWork(db) as uow:
        await uow.audit(actor_type="HUMAN", actor_id=user["sub"], action="FAILURE_TEST_RUN", record_type="trust",
                        record_id="failure-test", summary=f"Failure test: {sum(x['passed'] for x in results)}/"
                                                          f"{len(results)} scenarios safe")
    return {"passed": passed, "scenarios": results, "live_now": live,
            "note": "Each scenario affects only this request. To show it for real, stop the laptop worker."}
