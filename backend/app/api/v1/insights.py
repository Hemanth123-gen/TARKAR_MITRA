"""Numbers for the staff dashboards: bottlenecks (supervisor) and the hotspot map (officers and admin)."""
from typing import Annotated

from fastapi import APIRouter, Depends

from app.dependencies import DbSession, require_roles
from app.services import insights_service as svc

router = APIRouter(prefix="/insights", tags=["insights"])
ADMIN_MIN_CELL = 3  # admins never read complaints (A-ADMIN-NO-CONTENT), so very small counts are hidden from them


@router.get("/bottlenecks", dependencies=[Depends(require_roles("SUPERVISOR"))])
async def bottlenecks(db: DbSession):
    """Where tickets are stuck and why, by department, stage and taluka."""
    return await svc.bottlenecks(db)


@router.get("/hotspots")
async def hotspots(db: DbSession, user: Annotated[
        dict, Depends(require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR", "ADMIN"))]):
    """Duty officers see their own department; the other roles see the whole district. No sensitive tickets."""
    if user["role"] == "OFFICER":
        return await svc.hotspots(db, department_id=user.get("dept") or "")
    return await svc.hotspots(db, min_cell=ADMIN_MIN_CELL if user["role"] == "ADMIN" else 1)
