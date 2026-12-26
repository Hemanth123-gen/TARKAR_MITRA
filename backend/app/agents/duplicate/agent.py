"""Duplicate Detection Agent: finds open complaints about the same incident for OFFICER confirmation.

>= 0.82 similarity + same taluka + 72 h  -> suggested incident group
0.75 - 0.82                              -> 'unclear': queued for an LLM check (job), officer decides
"""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.duplicate import service, similarity
from app.agents.result import AgentResult
from app.config import get_settings
from app.core import job_queue
from app.core.unit_of_work import UnitOfWork
from app.database.models import Grievance


async def run(db: AsyncSession, grievance: Grievance) -> AgentResult:
    s = get_settings()
    if grievance.embedding is None:
        return AgentResult(agent="duplicate", action="DUPLICATE_CHECK_SKIPPED", record_type="grievance",
                           record_id=grievance.grievance_id, summary="No embedding (model unavailable); skipped",
                           model="bge-m3", output={"candidates": [], "group_id": None})
    found = await similarity.candidates(db, grievance_id=grievance.grievance_id, embedding=list(grievance.embedding),
                                        taluka=grievance.taluka, window_hours=s.duplicate_window_hours,
                                        min_similarity=s.duplicate_unclear)
    strong = [c for c in found if c["similarity"] >= s.duplicate_strong]
    unclear = [c for c in found if c["similarity"] < s.duplicate_strong]
    group_id = await service.suggest_group(db, grievance, strong[0]) if strong else None
    if unclear:
        async with UnitOfWork(db):
            await job_queue.enqueue(db, "duplicate_llm_check",
                                    {"grievance_id": grievance.grievance_id,
                                     "candidates": [{"grievance_id": c["grievance_id"],
                                                     "similarity": c["similarity"]} for c in unclear]},
                                    priority=job_queue.priority_for(grievance.sensitive, grievance.priority))
    for c in found:
        c["band"] = "strong" if c["similarity"] >= s.duplicate_strong else "unclear"
    return AgentResult(
        agent="duplicate", action="DUPLICATE_CHECKED", record_type="grievance", record_id=grievance.grievance_id,
        summary=(f"{len(strong)} strong, {len(unclear)} unclear matches"
                 + (f"; suggested incident group {group_id} (officer confirms)" if group_id else "")),
        confidence=found[0]["similarity"] if found else None, model="bge-m3",
        output={"candidates": found, "group_id": group_id},
    )
