"""Shared state passed between graph nodes. Holds IDs and AI advice only, never name/mobile (no PII in checkpoints)."""
from __future__ import annotations

from typing import Annotated, TypedDict


def _merge(a: dict | None, b: dict | None) -> dict:
    return {**(a or {}), **(b or {})}


class GrievanceState(TypedDict, total=False):
    draft_id: str
    trace_id: str | None
    text: str
    language: str
    channel: str
    # intake phase (before the citizen confirms)
    draft: dict
    draft_fallback: bool
    intake_model: str | None
    embedding: list[float] | None
    preview: dict  # similar cases + agreement scores shown with the draft
    confidence: float
    # after confirm
    grievance_id: str
    llm_confidence: float | None
    # results of parallel branches are merged, not overwritten
    results: Annotated[dict, _merge]
    final_status: str
