"""Pauses the flow for citizen confirmation. The citizen's answer resumes it with the new ticket's ID only."""
from __future__ import annotations

from langgraph.types import interrupt

from app.graph.state import GrievanceState


async def wait_for_citizen(state: GrievanceState) -> dict:
    """Pause here. Resumed by confirmation_service with {"grievance_id": ..., "llm_confidence": ...}."""
    answer = interrupt({"draft_id": state["draft_id"], "draft": state.get("draft"),
                        "confidence": state.get("confidence"), "label": "AI-generated, please check"})
    return {"grievance_id": answer["grievance_id"], "llm_confidence": answer.get("llm_confidence")}
