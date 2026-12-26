"""Connects duplicate detection to complaint data. Suggests incident groups; NEVER merges tickets."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.unit_of_work import UnitOfWork
from app.database.models import Grievance, IncidentGroup, IncidentGroupMember


async def suggest_group(db: AsyncSession, grievance: Grievance, best: dict) -> int:
    """Put this ticket in the best match's open group, or start a SUGGESTED group for both. Returns group id."""
    async with UnitOfWork(db) as uow:
        existing = await db.scalar(
            select(IncidentGroupMember.group_id).join(IncidentGroup, IncidentGroup.id == IncidentGroupMember.group_id)
            .where(IncidentGroupMember.grievance_id == best["grievance_id"], IncidentGroup.status != "REJECTED")
        )
        if existing is None:
            group = IncidentGroup(status="SUGGESTED", category_id=grievance.category_id, taluka=grievance.taluka,
                                  top_similarity=best["similarity"], suggested_by="duplicate")
            db.add(group)
            await db.flush()
            db.add(IncidentGroupMember(group_id=group.id, grievance_id=best["grievance_id"], similarity=None,
                                       added_by="duplicate"))
            group_id = group.id
        else:
            group_id = existing
        already = await db.get(IncidentGroupMember, (group_id, grievance.grievance_id))
        if already is None:
            db.add(IncidentGroupMember(group_id=group_id, grievance_id=grievance.grievance_id,
                                       similarity=best["similarity"], added_by="duplicate"))
        # the best match was itself only suggested if its group is not yet confirmed
        await uow.audit(actor_type="AI_SYSTEM", actor_id="duplicate-agent", agent="duplicate", model="bge-m3",
                        confidence=best["similarity"], action="INCIDENT_GROUP_SUGGESTED", record_type="incident_group",
                        record_id=str(group_id),
                        summary=f"AI suggested {grievance.grievance_id} + {best['grievance_id']} "
                                f"(similarity {best['similarity']}); officer must confirm")
    return group_id
