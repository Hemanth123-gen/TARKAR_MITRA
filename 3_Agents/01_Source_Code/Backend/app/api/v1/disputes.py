"""Citizen feedback and disputes. "Not fixed" or a dispute REOPENS the case and escalates it.

The citizen proves ownership with the secret tracking token or a citizen token (account login).
"""
from fastapi import APIRouter, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials

from app.api.v1.grievances import core_errors
from app.core import state_machine as sm
from app.dependencies import Credentials, DbSession
from app.schemas.grievance import CitizenFeedback, DisputeIn
from app.security import rate_limit, tokens
from app.services import grievance_service as svc

router = APIRouter(prefix="/grievances", tags=["disputes"])


async def _owner(db, grievance_id: str, tracking_token: str | None,
                 creds: HTTPAuthorizationCredentials | None) -> str | None:
    """Return the citizen id if the caller owns this grievance, else raise 404."""
    if tracking_token:
        g = await svc.grievance_by_tracking_token(db, tracking_token)
        if g is not None and g.grievance_id == grievance_id:
            return str(g.citizen_id) if g.citizen_id else None
    elif creds is not None:
        try:
            claims = tokens.decode(creds.credentials, "citizen")
        except tokens.TokenError:
            claims = None
        if claims:
            mine = {g.grievance_id for g in await svc.citizen_grievances(db, claims["sub"])}
            if grievance_id in mine:
                return claims["sub"]
    raise HTTPException(status_code=404, detail="Grievance not found")


@router.post("/{grievance_id}/feedback")
async def feedback(grievance_id: str, body: CitizenFeedback, request: Request, db: DbSession, creds: Credentials):
    """'Is it fixed?' Yes = close. No = reopen + escalate."""
    await rate_limit.enforce(db, f"feedback:ip:{rate_limit.client_ip(request)}", 20, 600)
    citizen_id = await _owner(db, grievance_id, body.tracking_token, creds)
    await db.rollback()
    try:
        g = await svc.citizen_feedback(db, grievance_id, citizen_id, body.fixed, body.comment)
    except (sm.TransitionDenied, sm.VersionConflict, sm.NotFound) as exc:
        raise core_errors(exc) from exc
    return {"grievance_id": g.grievance_id, "status": g.status, "status_label": svc.PUBLIC_STATUS_LABEL[g.status]}


@router.post("/{grievance_id}/dispute")
async def dispute(grievance_id: str, body: DisputeIn, request: Request, db: DbSession, creds: Credentials):
    await rate_limit.enforce(db, f"dispute:ip:{rate_limit.client_ip(request)}", 20, 600)
    citizen_id = await _owner(db, grievance_id, body.tracking_token, creds)
    await db.rollback()
    try:
        g = await svc.dispute(db, grievance_id, citizen_id, body.reason)
    except (sm.TransitionDenied, sm.VersionConflict, sm.NotFound) as exc:
        raise core_errors(exc) from exc
    return {"grievance_id": g.grievance_id, "status": g.status, "escalation_level": g.escalation_level}
