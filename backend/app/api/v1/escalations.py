"""Extension 07: escalation timeline of one case, and the cases escalated to the signed-in supervisor / senior officer.

GET /escalations/cases/{id}   every escalation step under the one complaint ID (staff who may open the case),
                              plus reminders sent to a silent citizen (Extension 05)
GET /escalations/mine         open cases this supervisor / senior officer now holds, plus human-intervention flags
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select

from app.agents.policy import service as access_policy
from app.core import state_machine as sm
from app.database.models import Alert, CitizenReminder, EscalationEvent, Grievance, StaffUser
from app.dependencies import DbSession, require_roles
from app.escalation.service import LEVEL_NAME, OPEN
from app.services import grievance_service as svc

router = APIRouter(prefix="/escalations", tags=["escalation"])
STAFF = require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR", "ADMIN")


async def _names(db, ids) -> dict:
    ids = [i for i in ids if i]
    if not ids:
        return {}
    rows = (await db.execute(select(StaffUser.id, StaffUser.display_name).where(StaffUser.id.in_(ids)))).all()
    return {r[0]: r[1] for r in rows}


@router.get("/cases/{grievance_id}")
async def case_timeline(grievance_id: str, db: DbSession, user: Annotated[dict, Depends(STAFF)]):
    g = await db.get(Grievance, grievance_id)
    if g is None:
        raise HTTPException(404, "Not found")
    view = await access_policy.view_level(svc.staff_actor(user).as_opa(), sm.ticket_for_opa(g))
    if view.outcome not in ("FULL", "MASKED_IDENTITY", "TICKET_ONLY"):
        raise HTTPException(404, "Not found")
    rows = (await db.scalars(select(EscalationEvent).where(EscalationEvent.grievance_id == grievance_id)
                             .order_by(EscalationEvent.id))).all()
    names = await _names(db, {r.owner_id for r in rows} | {g.escalated_to})
    # Extension 05: reminders sent to a silent citizen, and whether an urgent silent case was flagged for a person
    reminders = (await db.scalars(select(CitizenReminder).where(CitizenReminder.grievance_id == grievance_id)
                                  .order_by(CitizenReminder.id))).all()
    silent = await db.scalar(select(Alert.id).where(Alert.grievance_id == grievance_id,
                                                    Alert.kind == "CITIZEN_SILENT").limit(1))
    return {
        "level": g.escalation_level, "level_name": LEVEL_NAME.get(g.escalation_level, "senior officer"),
        "owner": names.get(g.escalated_to), "level_due_at": g.level_due_at, "needs_human": g.needs_human,
        "submitted_at": g.created_at, "original_due_at": g.sla_due_at,
        "reminders": [{"kind": r.kind, "number": r.number, "sent_at": r.sent_at} for r in reminders],
        "citizen_silent": silent is not None,
        "steps": [{"at": r.at, "trigger": r.trigger, "from_level": r.from_level, "to_level": r.to_level,
                   "to_name": LEVEL_NAME.get(r.to_level), "owner": names.get(r.owner_id), "reason": r.reason,
                   "previous_due": r.previous_due, "new_due": r.new_due, "human_intervention": r.human_intervention}
                  for r in rows],
    }


@router.get("/mine")
async def mine(db: DbSession, user: Annotated[dict, Depends(require_roles("SUPERVISOR"))]):
    me = uuid.UUID(user["sub"])
    rows = (await db.scalars(select(Grievance).where(
        Grievance.status.in_(OPEN), or_(Grievance.escalated_to == me, Grievance.needs_human.is_(True)))
        .order_by(Grievance.needs_human.desc(), Grievance.level_due_at.asc().nulls_last()).limit(200))).all()
    return [{"grievance_id": g.grievance_id, "category_id": g.category_id, "department_id": g.department_id,
             "status": g.status, "level": g.escalation_level, "level_due_at": g.level_due_at,
             "needs_human": g.needs_human, "mine": g.escalated_to == me, "sensitive": g.sensitive,
             "taluka": None if g.sensitive else g.taluka} for g in rows]
