"""Mock department systems: n8n delivers work orders here (POST /webhooks/{department_id}).

Every request must carry X-Takrar-Signature (HMAC-SHA256 over "timestamp.body", 5-minute window), so fakes and
replays are rejected BEFORE anything is stored. The same event_id is stored once (idempotent).
Departments (and judges) can read their inbox: GET /webhooks/{department_id}/inbox.
"""
from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.core.unit_of_work import UnitOfWork
from app.database.models import Department, DepartmentInbox
from app.dependencies import DbSession, require_roles
from app.security import webhook_signing

router = APIRouter(prefix="/webhooks", tags=["department webhooks (mock)"])
MAX_BODY = 64 * 1024


@router.post("/{department_id}", status_code=202)
async def receive(department_id: str, request: Request, db: DbSession):
    body = await request.body()
    if len(body) > MAX_BODY:
        raise HTTPException(status_code=413, detail="Too large")
    if not webhook_signing.verify(body, request.headers.get("x-takrar-signature", ""), get_settings().webhook_secret):
        raise HTTPException(status_code=401, detail="Bad or missing signature")
    if await db.get(Department, department_id) is None:
        raise HTTPException(status_code=404, detail="Unknown department")
    try:
        event = json.loads(body)
        event_id, event_type = str(event["event_id"])[:80], str(event["event_type"])[:40]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(status_code=422, detail="event_id and event_type are required") from None
    async with UnitOfWork(db) as uow:
        row = await db.execute(insert(DepartmentInbox).values(
            department_id=department_id, event_id=event_id, event_type=event_type,
            grievance_id=(str(event.get("grievance_id"))[:20] if event.get("grievance_id") else None),
            payload=event).on_conflict_do_nothing(index_elements=["event_id"]).returning(DepartmentInbox.id))
        new_id = row.scalar()
        if new_id is not None:
            await uow.audit(actor_type="SYSTEM", actor_id="n8n", action="WORK_ORDER_RECEIVED",
                            record_type="grievance", record_id=str(event.get("grievance_id") or event_id)[:64],
                            summary=f"Department {department_id} received {event_type} (signed webhook)")
    return {"accepted": True, "duplicate": new_id is None}


@router.get("/{department_id}/inbox")
async def inbox(department_id: str, db: DbSession,
                user: Annotated[dict, Depends(require_roles("OFFICER", "SUPERVISOR"))], limit: int = 50):
    if user["role"] == "OFFICER" and user.get("dept") != department_id:
        raise HTTPException(status_code=403, detail="Not your department")
    rows = (await db.scalars(select(DepartmentInbox).where(DepartmentInbox.department_id == department_id)
                             .order_by(DepartmentInbox.received_at.desc()).limit(min(limit, 200)))).all()
    return [{"event_id": r.event_id, "event_type": r.event_type, "grievance_id": r.grievance_id,
             "work_order": r.payload.get("work_order"), "received_at": r.received_at} for r in rows]
