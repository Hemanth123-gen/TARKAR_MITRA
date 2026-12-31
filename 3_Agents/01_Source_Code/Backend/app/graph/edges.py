"""Conditional transitions. Sensitive / low-confidence / unknown cases go to humans via the OPA gates;
every case still gets memory, duplicate and prediction results so the officer sees full context."""
from __future__ import annotations

from app.graph.state import GrievanceState


def entry(state: GrievanceState) -> str:
    """Already-confirmed submissions (typed form, walk-in) skip intake and start at the first policy gate."""
    return "gate1" if state.get("grievance_id") else "intake"
