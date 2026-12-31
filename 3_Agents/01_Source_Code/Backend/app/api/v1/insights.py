"""Numbers for the staff dashboards: bottlenecks (supervisor), the hotspot map (officers and admin) and recurring
hotspots with proposed preventive inspections (Extension 06)."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from app.dependencies import DbSession, require_roles
from app.hotspots import service as hotspots_service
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


# ---------------- Extension 06: recurring hotspots ----------------
class HotspotDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    decision: Literal["ACCEPTED", "DISMISSED"]
    note: str | None = Field(default=None, max_length=500)


@router.get("/recurring")
async def recurring(db: DbSession, user: Annotated[dict, Depends(require_roles("OFFICER", "SUPERVISOR"))],
                    taluka: Annotated[str | None, Query(max_length=40)] = None):
    """Problems that came back in the same place after a repair (with case IDs, dates, uncertainty and a proposed
    preventive inspection), and, for contrast, many reports that were only one incident."""
    return await hotspots_service.recurring(db, user.get("dept") if user["role"] == "OFFICER" else None, taluka)


@router.post("/recurring/{key}/review")
async def review_recurring(key: str, body: HotspotDecision, db: DbSession,
                           user: Annotated[dict, Depends(require_roles("OFFICER", "SUPERVISOR"))]):
    """The officer decides on the proposed preventive inspection. Nothing happens without this decision."""
    spot = await hotspots_service.review(db, key, body.decision, body.note, user["sub"],
                                         user.get("dept") if user["role"] == "OFFICER" else None)
    if not spot:
        raise HTTPException(404, "Hotspot not found")
    return {"key": key, "decision": body.decision}
