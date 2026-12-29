"""Policy Agent: prepares OPA input and reads the decision. OPA decides; this agent never overrides it.

Gate 1 (right after the citizen confirms): locks sensitive / identity-hiding / unknown cases into
           HUMAN_REVIEW immediately, before any other step can fail.
Gate 2 (final): uses the final confidence (LLM + RAG + keyword) -> ROUTED or HUMAN_REVIEW.
"""
from __future__ import annotations

from app.agents.policy import service as policy
from app.agents.result import AgentResult

LOCK_RULES = {"R-SENSITIVE", "R-IDENTITY-HIDING", "R-UNKNOWN-CATEGORY", "OPA-UNAVAILABLE"}


async def gate(record_id: str, *, gate_no: int, category_id: str, confidence: float | None,
               danger_words: list[str], taluka: str | None = None) -> AgentResult:
    d = await policy.route(category_id, confidence, danger_words, taluka)
    lock = bool(LOCK_RULES & set(d.reasons))
    if gate_no == 1:
        outcome = "HUMAN_REVIEW" if lock else "CONTINUE"
    else:
        outcome = d.outcome
    why = ", ".join(d.reasons) or "no blocking rule"
    return AgentResult(
        agent="policy", action=f"POLICY_GATE_{gate_no}_{outcome}", record_type="grievance", record_id=record_id,
        summary=f"Gate {gate_no}: {outcome} ({why}); confidence {confidence}",
        confidence=confidence, model="opa", rule_ids=list(d.reasons),
        policy_version=f"{d.policy_version}/{d.extra.get('data_version') or 'V1'}" if d.policy_version else None,
        output={"outcome": outcome, "reasons": list(d.reasons), "department_id": d.extra.get("department_id"),
                "policy_version": d.policy_version},
    )
