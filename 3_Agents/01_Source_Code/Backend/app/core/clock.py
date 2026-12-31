"""UTC time source (server clock is NTP-synced) with the demo-clock hook.

utc_now()            real time: audit log, tokens, OTP expiry. Never shifted.
business_now(db)     real time + demo offset: SLA deadlines and alerts only.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.mock import demo_clock


def utc_now() -> datetime:
    return datetime.now(UTC)


async def business_now(db: AsyncSession) -> datetime:
    return utc_now() + timedelta(seconds=await demo_clock.get_offset(db))
