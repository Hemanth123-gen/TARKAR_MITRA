"""Prediction Agent: likely SLA breach + recurrence, flagged BEFORE the delay happens. Advice only."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.prediction import service
from app.agents.result import AgentResult
from app.config import get_settings
from app.database.models import Grievance

HIGH_RISK = 0.6


async def run(db: AsyncSession, g: Grievance) -> AgentResult:
    s = get_settings()
    risk = await service.estimate(db, g.category_id, g.taluka)
    recent = await service.count_recent(db, g.category_id, g.taluka, g.locality, s.recurrence_days)
    recurring = recent >= s.recurrence_count
    return AgentResult(
        agent="prediction", action="RISK_PREDICTED", record_type="grievance", record_id=g.grievance_id,
        summary=(f"SLA breach risk {risk.probability:.0%} from {risk.basis} (demo SLA values); "
                 f"{recent} similar in {s.recurrence_days} days{' - RECURRING' if recurring else ''}"),
        confidence=risk.probability, model="history-statistics",
        output={"delay_risk": risk.probability, "basis": risk.basis, "sample_size": risk.sample_size,
                "predicted_late": risk.probability >= HIGH_RISK, "recurrence": recurring, "recent_count": recent},
    )
