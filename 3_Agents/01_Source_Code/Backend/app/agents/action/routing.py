"""Maps the case to the department's duty officer (the Category Master's default assignee)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import StaffUser


async def duty_officer(db: AsyncSession, department_id: str | None) -> StaffUser | None:
    if department_id is None:
        return None
    return await db.scalar(select(StaffUser).where(StaffUser.role == "OFFICER", StaffUser.is_active.is_(True),
                                                   StaffUser.department_id == department_id)
                           .order_by(StaffUser.created_at).limit(1))
