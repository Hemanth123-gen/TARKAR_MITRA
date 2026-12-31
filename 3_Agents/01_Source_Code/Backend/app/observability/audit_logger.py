"""Writes AI agent results to the hash-chained audit log (actor = AI_SYSTEM)."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.result import AgentResult
from app.core.unit_of_work import UnitOfWork


async def log_agent(db: AsyncSession, r: AgentResult, trace_id: str | None = None) -> None:
    async with UnitOfWork(db) as uow:
        await uow.audit(actor_type="AI_SYSTEM", actor_id=f"{r.agent}-agent", agent=r.agent, model=r.model,
                        confidence=r.confidence, action=r.action, record_type=r.record_type, record_id=r.record_id,
                        rule_ids=r.rule_ids, policy_version=r.policy_version, summary=r.summary, trace_id=trace_id)
