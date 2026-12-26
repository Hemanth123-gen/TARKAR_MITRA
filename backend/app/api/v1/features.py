"""Feature flags: list (supervisor/admin) and one-click on/off (admin). Every change is audited and sent to OPA."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict

from app.dependencies import DbSession, require_roles
from app.services import feature_flags

router = APIRouter(prefix="/features", tags=["feature flags"])


class FlagChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool


@router.get("")
async def list_flags(db: DbSession, _: Annotated[dict, Depends(require_roles("SUPERVISOR", "ADMIN"))]):
    await feature_flags.ensure_known(db)
    return [{"key": f.key, "enabled": f.enabled, "description": f.description, "updated_by": f.updated_by,
             "updated_at": f.updated_at} for f in await feature_flags.all_flags(db)]


@router.put("/{key}")
async def change_flag(key: str, body: FlagChange, db: DbSession,
                      user: Annotated[dict, Depends(require_roles("ADMIN"))]):
    try:
        flag = await feature_flags.set_flag(db, key, body.enabled, user["sub"])
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown feature") from None
    return {"key": flag.key, "enabled": flag.enabled}
