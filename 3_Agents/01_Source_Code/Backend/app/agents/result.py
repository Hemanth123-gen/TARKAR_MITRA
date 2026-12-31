"""Every agent returns the 8 audit fields: actor, time, model, confidence, action, record, rule, summary."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentResult:
    agent: str                      # 3 model / agent (agent name)
    action: str                     # 5 action / tool
    record_type: str                # 6 affected record
    record_id: str
    summary: str                    # 8 short summary (no personal data)
    confidence: float | None = None  # 4 confidence
    model: str | None = None        # 3 model name (e.g. qwen3:4b, bge-m3, opa, rules)
    rule_ids: list[str] = field(default_factory=list)  # 7 policy rule
    policy_version: str | None = None
    output: dict[str, Any] = field(default_factory=dict)  # data for the next node (not audited)
    ms: int = 0
    # 1 actor = AI_SYSTEM and 2 time = written by the audit chain
