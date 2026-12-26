"""SLA alerts for officers. Officers see their department's alerts; the sensitive-case officer sees only
sensitive alerts (which carry no complaint details); supervisors see all; admins see none (A-ADMIN-NO-CONTENT)."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from app.core.clock import utc_now
from app.core.unit_of_work import UnitOfWork
from app.database.models import Alert
from app.dependencies import DbSession, require_roles

router = APIRouter(prefix="/alerts", tags=["sla alerts"])
VIEWERS = require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR")


def _visible(query, user: dict):
    role = user["role"]
    if role == "OFFICER":
        return query.where(Alert.audience == "DEPARTMENT", Alert.department_id == user.get("dept"))
    if role == "SENSITIVE_OFFICER":
        return query.where(Alert.audience == "SENSITIVE_OFFICER")
    return query  # SUPERVISOR


def _out(a: Alert) -> dict:
    return {"id": a.id, "grievance_id": a.grievance_id, "kind": a.kind, "level": a.level, "audience": a.audience,
            "department_id": a.department_id, "message": a.message, "created_at": a.created_at,
            "acknowledged_by": a.acknowledged_by, "acknowledged_at": a.acknowledged_at}


@router.get("")
async def list_alerts(db: DbSession, user: Annotated[dict, Depends(VIEWERS)],
                      open_only: bool = True, grievance_id: str | None = Query(None, max_length=20),
                      limit: int = Query(50, ge=1, le=200)):
    query = _visible(select(Alert), user)
    if grievance_id:
        query = query.where(Alert.grievance_id == grievance_id)
    if open_only:
        query = query.where(Alert.acknowledged_at.is_(None))
    rows = (await db.scalars(query.order_by(Alert.created_at.desc()).limit(limit))).all()
    return [_out(a) for a in rows]


@router.post("/{alert_id}/ack")
async def acknowledge(alert_id: int, db: DbSession, user: Annotated[dict, Depends(VIEWERS)]):
    alert = await db.scalar(_visible(select(Alert).where(Alert.id == alert_id), user))
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    async with UnitOfWork(db) as uow:
        alert = await db.get(Alert, alert_id, with_for_update=True, populate_existing=True)
        if alert.acknowledged_at is None:
            alert.acknowledged_by, alert.acknowledged_at = user["sub"], utc_now()
            await uow.audit(actor_type="HUMAN", actor_id=user["sub"], action="ALERT_ACKNOWLEDGED",
                            record_type="grievance", record_id=alert.grievance_id,
                            summary=f"{alert.kind} alert (level {alert.level}) acknowledged")
    return _out(alert)
