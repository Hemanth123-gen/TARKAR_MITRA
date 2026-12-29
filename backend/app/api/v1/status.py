"""Status and timeline. Every change goes through the Core (OPA check + audit + outbox in one transaction)."""
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select

from app.api.v1.grievances import STAFF, core_errors
from app.config import get_settings
from app.core import idempotency
from app.core import state_machine as sm
from app.core.unit_of_work import UnitOfWork
from app.database.models import Grievance, GrievanceStatusHistory
from app.dependencies import DbSession
from app.evidence import service as evidence
from app.linked_tasks import service as linked_tasks
from app.schemas.grievance import PinLookup, StatusChange
from app.security import rate_limit
from app.services import grievance_service as svc

router = APIRouter(tags=["status"])


@router.patch("/grievances/{grievance_id}/status")
async def change_status(
    grievance_id: str, body: StatusChange, db: DbSession, user: Annotated[dict, Depends(STAFF)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
):
    key = idempotency.validate_key(idempotency_key)
    req_hash = idempotency.request_hash({"id": grievance_id, **body.model_dump(), "by": user["sub"]})
    stored = await idempotency.lookup(db, key, "grievance.status", req_hash)
    if stored is not None:
        return stored.response_body
    await db.rollback()
    if body.to_status in ("RESOLVED", "CLOSED"):  # Extension 03: open while a required linked task is not done
        waiting = await linked_tasks.open_required(db, grievance_id)
        if waiting:
            raise HTTPException(status_code=409, detail={
                "message": f"Task(s) {', '.join(map(str, waiting))} must be finished before the complaint can be "
                           "marked resolved.", "rules": ["K-TASKS-OPEN"]})
        # Extension 04: doubtful repair photos must be accepted by a person first (an AI check alone proves nothing)
        blockers = await evidence.resolve_blockers(db, grievance_id) if body.to_status == "RESOLVED" else []
        if blockers:
            raise HTTPException(status_code=409, detail={"message": " ".join(blockers), "rules": ["E-EVIDENCE"]})
        await db.rollback()
    try:
        result = await sm.transition(db, grievance_id, sm.Status(body.to_status), svc.staff_actor(user),
                                     reason=body.reason, expected_version=body.expected_version)
    except (sm.TransitionDenied, sm.VersionConflict, sm.NotFound) as exc:
        raise core_errors(exc) from exc
    out = {"grievance_id": grievance_id, "from": result.from_status, "to": result.grievance.status,
           "version": result.grievance.version}
    async with UnitOfWork(db):
        idempotency.remember(db, key, "grievance.status", req_hash, 200, out)
    return out


@router.get("/status/track/{token}")
async def track(token: str, request: Request, db: DbSession):
    """Citizen tracking link: status only, no personal data."""
    await rate_limit.enforce(db, f"track:ip:{rate_limit.client_ip(request)}", get_settings().track_limit_per_ip, 600)
    if not 16 <= len(token) <= 64:
        raise HTTPException(status_code=404, detail="Link not found or expired")
    g = await svc.grievance_by_tracking_token(db, token)
    if g is None:
        raise HTTPException(status_code=404, detail="Link not found or expired")
    return await svc.public_view(db, g)


@router.post("/status/track/pin")
async def track_by_pin(body: PinLookup, request: Request, db: DbSession):
    """Walk-in backup: ticket number + 6-digit PIN. 5 tries per ticket per 15 minutes."""
    await rate_limit.enforce(db, f"pin:ip:{rate_limit.client_ip(request)}", 20, 900)
    await rate_limit.enforce(db, f"pin:ticket:{body.grievance_id}", 5, 900)
    g = await svc.grievance_by_pin(db, body.grievance_id, body.pin)
    if g is None:
        raise HTTPException(status_code=404, detail="Ticket number or PIN is wrong")
    return await svc.public_view(db, g)


@router.get("/grievances/{grievance_id}/timeline")
async def timeline(grievance_id: str, db: DbSession, user: Annotated[dict, Depends(STAFF)]):
    g = await db.get(Grievance, grievance_id)
    if g is None or await svc.staff_view(db, g, svc.staff_actor(user)) is None:
        raise HTTPException(status_code=404, detail="Grievance not found")
    rows = (await db.scalars(select(GrievanceStatusHistory).where(GrievanceStatusHistory.grievance_id == grievance_id)
                             .order_by(GrievanceStatusHistory.id))).all()
    return [{"from": r.from_status, "to": r.to_status, "actor_type": r.actor_type, "reason": r.reason,
             "rules": r.rule_ids, "at": r.created_at} for r in rows]
