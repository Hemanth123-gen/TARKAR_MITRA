"""Confirm or reject AI-suggested incident groups. Tickets are NEVER merged; each keeps its own ID and status."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update

from app.core.clock import utc_now
from app.core.unit_of_work import UnitOfWork
from app.database.models import Grievance, IncidentGroup, IncidentGroupMember
from app.dependencies import DbSession, require_roles
from app.services import grievance_service as svc
from app.services import priority_service

router = APIRouter(prefix="/incidents", tags=["incidents"])
DECIDERS = require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR")


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: bool
    note: str | None = Field(None, max_length=300)


async def _members(db, group_id: int, status: str | None = None) -> list[Grievance]:
    query = select(IncidentGroupMember.grievance_id).where(IncidentGroupMember.group_id == group_id)
    if status:
        query = query.where(IncidentGroupMember.status == status)
    ids = (await db.scalars(query)).all()
    return [g for g in [await db.get(Grievance, i) for i in ids] if g is not None]


@router.get("/{group_id}")
async def get_group(group_id: int, db: DbSession, user: Annotated[dict, Depends(DECIDERS)]):
    group = await db.get(IncidentGroup, group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Group not found")
    actor = svc.staff_actor(user)
    rows = (await db.execute(select(IncidentGroupMember.grievance_id, IncidentGroupMember.status)
                             .where(IncidentGroupMember.group_id == group_id))).all()
    members, hidden = [], 0
    for gid, member_status in rows:
        g = await db.get(Grievance, gid)
        view = await svc.staff_view(db, g, actor) if g else None
        if view is None:
            hidden += 1
        else:
            members.append({**view, "member_status": member_status})
    return {"group_id": group.id, "status": group.status, "category_id": group.category_id, "taluka": group.taluka,
            "members": members, "hidden_members": hidden,
            "pending_suggestions": sum(m["member_status"] == "SUGGESTED" for m in members)}


@router.post("/{group_id}/decision")
async def decide(group_id: int, body: Decision, db: DbSession, user: Annotated[dict, Depends(DECIDERS)]):
    """Officer confirms ("same incident") or rejects the AI's PENDING suggestions. Must be allowed to see every
    member. Works for a new group and for new suggestions added to an already-confirmed group."""
    group = await db.get(IncidentGroup, group_id)
    if group is None:
        raise HTTPException(status_code=404, detail="Group not found")
    actor = svc.staff_actor(user)
    members = await _members(db, group_id)
    if any([await svc.staff_view(db, g, actor) is None for g in members]):
        raise HTTPException(status_code=403, detail="You cannot decide on tickets you are not allowed to see")
    pending = await _members(db, group_id, status="SUGGESTED")
    if not pending:
        raise HTTPException(status_code=409, detail="Nothing waiting for a decision in this group")
    new_status = "CONFIRMED" if body.confirm else "REJECTED"
    async with UnitOfWork(db) as uow:
        group = await db.get(IncidentGroup, group_id, with_for_update=True, populate_existing=True)
        await db.execute(update(IncidentGroupMember).where(IncidentGroupMember.group_id == group_id,
                                                           IncidentGroupMember.status == "SUGGESTED")
                         .values(status=new_status))
        if group.status == "SUGGESTED":  # first decision decides the group itself
            group.status = new_status
        group.decided_by, group.decided_at = user["sub"], utc_now()
        await uow.audit(actor_type="HUMAN", actor_id=user["sub"], action=f"INCIDENT_MEMBERS_{new_status}",
                        record_type="incident_group", record_id=str(group_id),
                        summary=f"Officer {new_status.lower()} {len(pending)} suggested ticket(s) in group "
                                f"{group_id} (group now {group.status.lower()})"
                                + (f": {body.note[:200]}" if body.note else ""))
        raised = await priority_service.refresh_for_group(db, uow, group_id) if body.confirm else []
    return {"group_id": group_id, "group_status": group.status, "decided": [g.grievance_id for g in pending],
            "status": new_status, "priority_raised": raised}
