"""Demo controls (DEMO_MODE only): move the business clock forward to show SLA alerts on cue, and run the
SLA check now instead of waiting 10 minutes. Refused outside demo mode. Every use is audited."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.config import get_settings
from app.core.clock import business_now, utc_now
from app.core.unit_of_work import UnitOfWork
from app.dependencies import DbSession, require_roles
from app.mock import demo_clock
from app.services import sla_service

router = APIRouter(prefix="/demo", tags=["demo controls"])
CONTROLLERS = require_roles("SUPERVISOR", "ADMIN")


class ClockChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offset_hours: float = Field(ge=0, le=60 * 24)


def _demo_only() -> None:
    if not get_settings().demo_mode:
        raise HTTPException(status_code=404, detail="Not found")


@router.get("/clock")
async def get_clock(db: DbSession, _: Annotated[dict, Depends(CONTROLLERS)]):
    _demo_only()
    offset = await demo_clock.get_offset(db)
    return {"real_utc": utc_now(), "business_utc": await business_now(db), "offset_hours": round(offset / 3600, 2)}


@router.put("/clock")
async def set_clock(body: ClockChange, db: DbSession, user: Annotated[dict, Depends(CONTROLLERS)]):
    _demo_only()
    async with UnitOfWork(db) as uow:
        await demo_clock.set_offset(db, body.offset_hours * 3600)
        await uow.audit(actor_type="HUMAN", actor_id=user["sub"], action="DEMO_CLOCK_SET", record_type="app_setting",
                        record_id="demo_clock", summary=f"Demo business clock set to +{body.offset_hours} h")
    return {"offset_hours": body.offset_hours, "business_utc": await business_now(db)}


@router.post("/sla-check")
async def run_sla_check(db: DbSession, _: Annotated[dict, Depends(CONTROLLERS)]):
    _demo_only()
    r = await sla_service.scan(db)
    return {"scanned": r.scanned, "warnings": r.warnings, "escalations": r.escalations, "reminders": r.reminders,
            "silent_flagged": r.silent_flagged}
