"""Runs an agent step and records it twice: an audit row (our DB, source of truth) + a Langfuse span (masked)."""
from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.result import AgentResult
from app.observability import tracing
from app.observability.audit_logger import log_agent
from app.observability.pii_masking import mask


async def run_step(db: AsyncSession, name: str, work: Callable[[], Awaitable[AgentResult]], *,
                   trace_id: str | None, span_input: dict | None = None,
                   session_id: str | None = None) -> AgentResult:
    started = time.perf_counter()
    with tracing.span(name, as_type="agent", input=mask(span_input or {}), trace_id=trace_id,
                      session_id=session_id) as span:
        result = await work()
        result.ms = int((time.perf_counter() - started) * 1000)
        span.update(output=mask({"action": result.action, "summary": result.summary, "rules": result.rule_ids,
                                 "confidence": result.confidence, "model": result.model, "ms": result.ms}))
    await log_agent(db, result, trace_id)
    return result
