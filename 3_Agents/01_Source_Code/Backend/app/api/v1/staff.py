"""Staff directory for assignment (who can a complaint be given to). Names and roles only - no phone, no e-mail.

OFFICER / SENSITIVE_OFFICER: colleagues in their own department. SUPERVISOR: everyone, filter by department.
ADMIN and citizens: no access (admins manage settings, not people's work).
"""
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.database.models import StaffUser
from app.dependencies import DbSession, require_roles

router = APIRouter(prefix="/staff", tags=["staff"])
READERS = require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR")
ASSIGNABLE_ROLES = ("OFFICER", "SENSITIVE_OFFICER")  # same rule as grievance_service.assign


@router.get("")
async def list_staff(db: DbSession, user: Annotated[dict, Depends(READERS)],
                     department_id: Annotated[str | None, Query(max_length=20)] = None):
    query = select(StaffUser).where(StaffUser.is_active.is_(True), StaffUser.role.in_(ASSIGNABLE_ROLES))
    if user["role"] != "SUPERVISOR":
        query = query.where(StaffUser.department_id == user.get("dept"))
    elif department_id:
        query = query.where(StaffUser.department_id == department_id)
    rows = (await db.scalars(query.order_by(StaffUser.display_name).limit(200))).all()
    return [{"id": str(s.id), "display_name": s.display_name, "role": s.role, "department_id": s.department_id}
            for s in rows]
