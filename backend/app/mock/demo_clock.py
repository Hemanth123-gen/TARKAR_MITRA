"""Allows demo time to be controlled for SLA demonstrations.

Only BUSINESS time (SLA deadlines, alerts) moves. Audit timestamps always use real UTC time.
Works only when DEMO_MODE=true.
"""

from __future__ import annotations

import time

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings

KEY = "demo_clock_offset_seconds"
_cache: tuple[float, float] = (0.0, 0.0)  # (offset, fetched_at)
CACHE_SECONDS = 5


async def get_offset(db: AsyncSession) -> float:
    global _cache
    if not get_settings().demo_mode:
        return 0.0
    offset, fetched = _cache
    if time.monotonic() - fetched < CACHE_SECONDS:
        return offset
    value = await db.scalar(
        text("SELECT (value->>'seconds')::float FROM app_settings WHERE key = :k"), {"k": KEY}
    )
    _cache = (float(value or 0.0), time.monotonic())
    return _cache[0]


async def set_offset(db: AsyncSession, seconds: float) -> None:
    """Caller commits. Refused outside demo mode."""
    global _cache
    if not get_settings().demo_mode:
        raise PermissionError("demo clock is disabled (DEMO_MODE=false)")
    if not 0 <= seconds <= 60 * 86400:
        raise ValueError("demo clock can move forward 0-60 days only")
    await db.execute(
        text(
            "INSERT INTO app_settings (key, value, updated_at) "
            "VALUES (:k, jsonb_build_object('seconds', CAST(:s AS double precision)), now()) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()"
        ),
        {"k": KEY, "s": seconds},
    )
    _cache = (seconds, time.monotonic())
