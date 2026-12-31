"""Duplicate suggestions for one ticket (from the Duplicate agent). Officers decide; nothing is merged."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.api.v1.grievances import STAFF
from app.database.models import Grievance, IncidentGroup, IncidentGroupMember
from app.dependencies import DbSession
from app.services import grievance_service as svc

router = APIRouter(prefix="/duplicates", tags=["duplicates"])


@router.get("/{grievance_id}")
async def duplicates_for(grievance_id: str, db: DbSession, user: Annotated[dict, Depends(STAFF)]):
    g = await db.get(Grievance, grievance_id)
    if g is None or await svc.staff_view(db, g, svc.staff_actor(user)) is None:
        raise HTTPException(status_code=404, detail="Grievance not found")
    groups = (await db.execute(
        select(IncidentGroup.id, IncidentGroup.status, IncidentGroup.top_similarity)
        .join(IncidentGroupMember, IncidentGroupMember.group_id == IncidentGroup.id)
        .where(IncidentGroupMember.grievance_id == grievance_id))).all()
    return {"grievance_id": grievance_id, "candidates": g.duplicate_candidates,
            "groups": [{"group_id": r.id, "status": r.status,
                        "top_similarity": float(r.top_similarity) if r.top_similarity is not None else None}
                       for r in groups]}
