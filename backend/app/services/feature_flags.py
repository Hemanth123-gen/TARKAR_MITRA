"""Feature flags (plan section 10): every judge-requested feature ships OFF and is switched on/off in one click.

The flags live in Postgres (source of truth) and are copied into OPA as data.features, where the policy
takrar.features decides (F-FLAG-ON). Flags are never read by the route / transition / access / notify policies,
so a flag can never weaken a safety rule (F-NEVER-OVERRIDES-SAFETY, proved by OPA tests).
If OPA is unreachable, every feature counts as OFF (fail-closed).
"""
from __future__ import annotations

from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.policy import opa_client
from app.agents.policy import service as policy
from app.core.unit_of_work import UnitOfWork
from app.database.models import FeatureFlag

# Known features and what they do. New judge features are added here (default OFF).
KNOWN: dict[str, str] = {
    "public_hotspot_map": "Public page with complaint counts per taluka (aggregated, no personal data)",
}


async def ensure_known(db: AsyncSession) -> None:
    """Create missing flags (switched OFF). Existing flags keep their state."""
    async with UnitOfWork(db):
        for key, description in KNOWN.items():
            await db.execute(insert(FeatureFlag).values(key=key, enabled=False, description=description)
                             .on_conflict_do_nothing(index_elements=["key"]))


async def all_flags(db: AsyncSession) -> list[FeatureFlag]:
    """Only features that still exist (a removed feature's old row stays for the audit trail, but is not shown)."""
    rows = await db.scalars(select(FeatureFlag).where(FeatureFlag.key.in_(list(KNOWN))).order_by(FeatureFlag.key))
    return list(rows.all())


async def push_to_opa(db: AsyncSession) -> bool:
    await ensure_known(db)
    flags = {f.key: {"enabled": f.enabled} for f in await all_flags(db)}
    return await opa_client.put_data("features", flags)


async def set_flag(db: AsyncSession, key: str, enabled: bool, actor_id: str) -> FeatureFlag:
    if key not in KNOWN:
        raise KeyError(key)
    async with UnitOfWork(db) as uow:
        flag = await db.get(FeatureFlag, key, with_for_update=True)
        if flag is None:
            flag = FeatureFlag(key=key, enabled=enabled, description=KNOWN[key], updated_by=actor_id)
            db.add(flag)
        before = flag.enabled
        flag.enabled, flag.updated_by = enabled, actor_id
        await uow.audit(actor_type="HUMAN", actor_id=actor_id, action="FEATURE_FLAG_CHANGED",
                        record_type="feature_flag", record_id=key,
                        summary=f"Feature '{key}' {'ON' if enabled else 'OFF'} (was {'ON' if before else 'OFF'})")
    await push_to_opa(db)
    return flag


def require_feature(key: str):
    """FastAPI dependency: the endpoint answers 404 unless OPA says the feature is on."""
    async def check() -> None:
        if not await policy.feature_enabled(key):
            raise HTTPException(status_code=404, detail="Not found")
    return Depends(check)
