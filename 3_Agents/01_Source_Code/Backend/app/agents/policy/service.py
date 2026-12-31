"""Reusable policy evaluation interface. Every function is fail-closed.

If OPA cannot answer, the safe outcome is returned with reason 'OPA-UNAVAILABLE':
  route  -> HUMAN_REVIEW     transition -> denied
  access -> NONE             notify     -> denied        feature -> off
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.agents.policy import opa_client

OPA_UNAVAILABLE = "OPA-UNAVAILABLE"


@dataclass(frozen=True)
class PolicyDecision:
    outcome: str | bool  # route: "AI_ROUTE"/"HUMAN_REVIEW"; access: view level; others: bool
    reasons: list[str] = field(default_factory=list)
    policy_version: str | None = None
    extra: dict = field(default_factory=dict)


def _unavailable(safe_outcome: str | bool) -> PolicyDecision:
    return PolicyDecision(outcome=safe_outcome, reasons=[OPA_UNAVAILABLE])


async def route(category_id: str | None, confidence: float | None, danger_words: list[str],
                taluka: str | None = None) -> PolicyDecision:
    r = await opa_client.evaluate(
        "takrar/route",
        {"category_id": category_id, "confidence": confidence, "danger_words": danger_words, "taluka": taluka or ""},
    )
    if r is None or r.get("decision") not in ("AI_ROUTE", "HUMAN_REVIEW"):
        return _unavailable("HUMAN_REVIEW")
    return PolicyDecision(
        outcome=r["decision"],
        reasons=list(r.get("reasons", [])),
        policy_version=r.get("policy_version"),
        extra={"department_id": r.get("department_id"), "sla_days": r.get("sla_days"),
               "local_rule": r.get("local_rule", False), "data_version": r.get("data_version")},
    )


async def can_transition(actor: dict, ticket: dict, to_status: str) -> PolicyDecision:
    payload = {"actor": actor, "ticket": ticket, "to_status": to_status}
    r = await opa_client.evaluate("takrar/transition", payload)
    if r is None:
        return _unavailable(False)
    return PolicyDecision(outcome=r.get("allow") is True, reasons=list(r.get("reasons", [])),
                          policy_version=r.get("policy_version"))


VIEW_LEVELS = ("FULL", "MASKED_IDENTITY", "TICKET_ONLY", "NONE")


async def view_level(actor: dict, ticket: dict) -> PolicyDecision:
    r = await opa_client.evaluate("takrar/access", {"actor": actor, "ticket": ticket})
    if r is None or r.get("view") not in VIEW_LEVELS:
        return _unavailable("NONE")
    return PolicyDecision(outcome=r["view"], reasons=list(r.get("reasons", [])),
                          policy_version=r.get("policy_version"))


async def task_action(actor: dict, action: str, ticket: dict, task: dict | None = None) -> PolicyDecision:
    """Extension 03: may this actor create / work on / transfer / assign a linked task? (takrar.tasks)"""
    r = await opa_client.evaluate("takrar/tasks", {"actor": actor, "action": action, "ticket": ticket,
                                                    "task": task or {}})
    if r is None:
        return _unavailable(False)
    return PolicyDecision(outcome=r.get("allow") is True, reasons=list(r.get("reasons", [])),
                          policy_version=r.get("policy_version"))


async def may_notify(ticket: dict, recipient: str, includes_details: bool) -> PolicyDecision:
    r = await opa_client.evaluate(
        "takrar/notify", {"ticket": ticket, "recipient": recipient, "includes_details": includes_details}
    )
    if r is None:
        return _unavailable(False)
    return PolicyDecision(outcome=r.get("allow") is True, reasons=list(r.get("reasons", [])),
                          policy_version=r.get("policy_version"))


async def feature_enabled(feature: str) -> bool:
    r = await opa_client.evaluate("takrar/features", {"feature": feature})
    return bool(r and r.get("allow") is True)
