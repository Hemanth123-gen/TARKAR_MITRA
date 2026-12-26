"""Risk of missing the SLA, from history (category x taluka if >= 5 cases, else category, else overall).

Always reports the sample size. SLA values are DEMO values from the dataset.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import GrievanceHistory

MIN_SAMPLE = 5
_STATS: dict = {}


@dataclass
class Risk:
    probability: float
    basis: str
    sample_size: int


async def _load(db: AsyncSession) -> dict:
    if _STATS:
        return _STATS
    rows = (await db.execute(select(GrievanceHistory.category_id, GrievanceHistory.broad_location_taluka,
                                    GrievanceHistory.submission_date, GrievanceHistory.resolution_date,
                                    GrievanceHistory.sla_days)
                             .where(GrievanceHistory.resolution_date.is_not(None)))).all()
    counts: dict = defaultdict(lambda: [0, 0])  # key -> [breached, total]
    for cat, taluka, sub, res, sla in rows:
        breached = (res - sub).days > sla
        for key in ((cat, taluka), (cat, None), (None, None)):
            counts[key][0] += breached
            counts[key][1] += 1
    _STATS.update(counts)
    return _STATS


async def estimate(db: AsyncSession, category_id: str, taluka: str | None) -> Risk:
    stats = await _load(db)
    for key, label in (((category_id, taluka), f"{category_id} in {taluka}"), ((category_id, None), category_id),
                       ((None, None), "all categories")):
        breached, total = stats.get(key, (0, 0))
        if total >= MIN_SAMPLE or key == (None, None):
            prob = breached / total if total else 0.0
            return Risk(round(prob, 3), f"{label} (n={total})", total)
    return Risk(0.0, "no history", 0)
