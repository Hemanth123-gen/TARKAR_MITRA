"""Assign complaints through authorised workflows (OPA checks the move; Core records it)."""
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.v1.grievances import core_errors
from app.core import state_machine as sm
from app.dependencies import DbSession, require_roles
from app.schemas.grievance import Assignment
from app.services import grievance_service as svc

router = APIRouter(prefix="/grievances", tags=["assignments"])
ASSIGNERS = require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR")


@router.patch("/{grievance_id}/assignment")
async def assign(grievance_id: str, body: Assignment, db: DbSession, user: Annotated[dict, Depends(ASSIGNERS)]):
    try:
        g = await svc.assign(db, grievance_id, body.staff_id, svc.staff_actor(user), body.expected_version)
    except (sm.TransitionDenied, sm.VersionConflict, sm.NotFound, svc.ServiceError) as exc:
        raise core_errors(exc) from exc
    return {"grievance_id": g.grievance_id, "status": g.status, "assigned_to": str(g.assigned_to),
            "version": g.version}
