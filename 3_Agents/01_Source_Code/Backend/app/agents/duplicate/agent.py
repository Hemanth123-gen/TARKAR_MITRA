"""Duplicate Detection Agent: finds open complaints about the same incident for OFFICER confirmation.

>= 0.82 similarity + same taluka + 72 h  -> suggested incident group
0.75 - 0.82                              -> 'unclear': queued for an LLM check (job), officer decides
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base import run_step
from app.agents.duplicate import service, similarity
from app.agents.result import AgentResult
from app.config import get_settings
from app.core import job_queue
from app.core.unit_of_work import UnitOfWork
from app.database.models import Grievance


async def recheck_skipped(db: AsyncSession, limit: int = 50) -> int:
    """D3: a check skipped while the embedding model was down runs again once the case has its vector
    (the backfill job adds it later). Same agent, same audit row, same saved candidates as the workflow.
    Only open cases that were already routed: a SUBMITTED case still runs its own check in the workflow."""
    gids = (await db.execute(text(
        "SELECT g.grievance_id FROM grievances g "
        "WHERE g.embedding IS NOT NULL AND g.status IN ('ROUTED', 'HUMAN_REVIEW', 'ASSIGNED', 'IN_PROGRESS', "
        "'REOPENED') AND EXISTS (SELECT 1 FROM audit_log a WHERE a.record_id = g.grievance_id "
        "AND a.action = 'DUPLICATE_CHECK_SKIPPED') AND NOT EXISTS (SELECT 1 FROM audit_log a "
        "WHERE a.record_id = g.grievance_id AND a.action = 'DUPLICATE_CHECKED') "
        "ORDER BY g.created_at LIMIT :n"), {"n": limit})).scalars().all()
    for gid in gids:
        g = await db.get(Grievance, gid)
        res = await run_step(db, "duplicate", lambda g=g: run(db, g), trace_id=None,
                             span_input={"grievance_id": gid, "recheck": True}, session_id=gid)
        async with UnitOfWork(db):
            g = await db.get(Grievance, gid)
            g.duplicate_candidates = res.output["candidates"]
    return len(gids)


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
