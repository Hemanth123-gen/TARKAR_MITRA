"""Postgres queue (SKIP LOCKED); sensitive and critical first; timeout to human queue.

Priority: 0 = sensitive, 1 = critical, 3 = high, 5 = normal, 7 = low.
Many workers can claim at once: SKIP LOCKED hands each job to exactly one worker.
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utc_now
from app.database.models import Job

MAX_ATTEMPTS = 3


def priority_for(sensitive: bool, priority: str) -> int:
    if sensitive:
        return 0
    return {"CRITICAL": 1, "HIGH": 3, "MEDIUM": 5, "LOW": 7}.get(priority, 5)


async def enqueue(db: AsyncSession, job_type: str, payload: dict, priority: int = 5) -> Job:
    job = Job(job_type=job_type, payload=payload, priority=priority)
    db.add(job)
    await db.flush()
    return job


async def claim(db: AsyncSession, worker_id: str, job_types: list[str], timeout_seconds: int = 60) -> Job | None:
    """Take the most urgent available job. Caller commits."""
    row = await db.execute(
        text(
            """
            UPDATE job_queue SET status = 'RUNNING', locked_by = :w, locked_at = now(),
                   attempts = attempts + 1, timeout_at = now() + make_interval(secs => :t)
            WHERE id = (
                SELECT id FROM job_queue
                WHERE status = 'QUEUED' AND available_at <= now() AND job_type = ANY(:types)
                ORDER BY priority, available_at, id
                FOR UPDATE SKIP LOCKED LIMIT 1
            )
            RETURNING id
            """
        ),
        {"w": worker_id, "t": timeout_seconds, "types": job_types},
    )
    job_id = row.scalar()
    return await db.get(Job, job_id) if job_id else None


async def complete(db: AsyncSession, job: Job, result: dict) -> None:
    job.status, job.result, job.finished_at = "DONE", result, utc_now()


async def fail(db: AsyncSession, job: Job, error: str) -> None:
    """Retry with backoff; after MAX_ATTEMPTS the job goes to the human queue (never dropped)."""
    job.error = error[:1000]
    if job.attempts >= MAX_ATTEMPTS:
        job.status, job.finished_at = "HUMAN", utc_now()
    else:
        job.status = "QUEUED"
        job.available_at = utc_now() + timedelta(seconds=2 ** job.attempts)
        job.locked_by = None


async def reap_timeouts(db: AsyncSession) -> int:
    """Jobs whose worker vanished: retry or send to humans. Caller commits."""
    result = await db.execute(
        text(
            """
            UPDATE job_queue SET status = CASE WHEN attempts >= :max THEN 'HUMAN' ELSE 'QUEUED' END,
                   locked_by = NULL, error = 'worker timed out'
            WHERE status = 'RUNNING' AND timeout_at < now()
            """
        ),
        {"max": MAX_ATTEMPTS},
    )
    return result.rowcount or 0
