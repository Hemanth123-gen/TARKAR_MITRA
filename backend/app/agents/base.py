"""Runs an agent step and records it twice: an audit row (our DB, source of truth) + a Langfuse span (masked)."""
from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.result import AgentResult
from app.observability import tracing
from app.observability.audit_logger import log_agent
from app.observability.pii_masking import mask

# Change 6: structured results for the trace. IDs, codes and numbers only (no complaint text, summary or place).
SAFE = ("outcome", "reasons", "policy_version", "department_id", "rag_agreement", "keyword_fit", "rag_prior",
        "delay_risk", "basis", "sample_size", "predicted_late", "recurrence", "recent_count", "group_id", "fallback")


def safe_output(out: dict) -> dict:
    """Structured result for the trace. IDs and numbers only: no complaint text, summary or place."""
    data = {k: out[k] for k in SAFE if k in out}
    if out.get("similar_cases"):
        data["similar_case_ids"] = [c["case_id"] for c in out["similar_cases"]]
    if out.get("candidates"):
        data["duplicate_candidates"] = [{"id": c["grievance_id"], "similarity": c["similarity"]}
                                        for c in out["candidates"]]
    if out.get("draft"):
        data["draft"] = {k: out["draft"].get(k) for k in ("category_id", "severity", "urgency", "missing")}
    return data


async def run_step(db: AsyncSession, name: str, work: Callable[[], Awaitable[AgentResult]], *,
                   trace_id: str | None, span_input: dict | None = None,
                   session_id: str | None = None) -> AgentResult:
    started = time.perf_counter()
    with tracing.span(name, as_type="agent", input=mask(span_input or {}), trace_id=trace_id,
                      session_id=session_id) as span:
        result = await work()
        result.ms = int((time.perf_counter() - started) * 1000)
        span.update(output=mask({"action": result.action, "summary": result.summary, "rules": result.rule_ids,
                                 "confidence": result.confidence, "model": result.model, "ms": result.ms,
                                 "result": safe_output(result.output or {})}))
    await log_agent(db, result, trace_id)
    return result
