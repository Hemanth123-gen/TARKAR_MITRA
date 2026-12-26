"""Repeated-issue detection: same category + same taluka (and locality when known) >= 3 times in 30 days."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_now
from app.database.models import Grievance


async def count_recent(db: AsyncSession, category_id: str, taluka: str | None, locality: str | None,
                       days: int) -> int:
    if taluka is None:
        return 0
    since = await business_now(db) - timedelta(days=days)
    query = select(func.count()).select_from(Grievance).where(
        Grievance.category_id == category_id, Grievance.taluka == taluka, Grievance.created_at >= since)
    if locality:
        query = query.where(func.lower(Grievance.locality) == locality.lower())
    return int(await db.scalar(query) or 0)
