"""Registers and starts scheduled jobs (APScheduler).

Each job takes a Postgres advisory lock first, so with many API copies only one runs it per tick.
SLA checks run every 10 minutes (services/sla_service.py); feature flags are re-sent to OPA every 30 s.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import text

from app.agents.memory import embeddings
from app.core import audit_chain, job_queue
from app.database.connection import get_sessionmaker
from app.policy_updates import service as policy_updates
from app.security import rate_limit
from app.services import feature_flags, inference_gateway, sla_service, voice_retention

log = logging.getLogger(__name__)

LOCK_CHECKPOINT, LOCK_REAPER, LOCK_CLEANUP, LOCK_EMBED, LOCK_SLA = 7_101, 7_102, 7_103, 7_104, 7_105
LOCK_VOICE = 7_106


async def _with_lock(lock_id: int, work) -> None:
    async with get_sessionmaker()() as db:
        async with db.begin():
            got = await db.scalar(text("SELECT pg_try_advisory_xact_lock(:id)"), {"id": lock_id})
            if not got:
                return  # another copy is doing it
            await work(db)


async def audit_checkpoint() -> None:
    await _with_lock(LOCK_CHECKPOINT, audit_chain.create_checkpoint)


async def reap_jobs() -> None:
    async def work(db):
        n = await job_queue.reap_timeouts(db)
        if n:
            log.warning("job queue: %s timed-out jobs re-queued or sent to humans", n)
    await _with_lock(LOCK_REAPER, work)
    from app.services import confirmation_service  # imported here: it loads the agent workflow

    async with get_sessionmaker()() as db:  # own session: each move commits through the state machine
        moved = await confirmation_service.review_failed_routing(db)
    if moved:
        log.warning("job queue: %s case(s) whose routing failed 3 times sent to HUMAN_REVIEW", moved)


async def embed_missing() -> None:
    """Self-healing: vectors for history cases and tickets saved while the AI was offline."""
    async with get_sessionmaker()() as db:
        got = await db.scalar(text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK_EMBED})
        if not got:
            return
        try:
            await embeddings.backfill(db)
            from app.agents.duplicate import agent as duplicate_agent  # D3: checks skipped without a vector

            n = await duplicate_agent.recheck_skipped(db)
            if n:
                log.info("duplicate check re-run for %s case(s) skipped while the model was down", n)
        finally:
            await db.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_EMBED})
            await db.commit()


async def voice_cleanup() -> None:
    """Delete voice recordings older than 30 days (privacy notice)."""
    async with get_sessionmaker()() as db:
        got = await db.scalar(text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK_VOICE})
        await db.commit()
        if not got:
            return
        try:
            removed = await voice_retention.purge(db)
            if removed:
                log.info("voice retention: %s recording(s) deleted", removed)
        finally:
            await db.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_VOICE})
            await db.commit()


async def sla_check() -> None:
    """Single SLA leader: a session advisory lock, so many API copies never send duplicate alerts."""
    async with get_sessionmaker()() as db:
        got = await db.scalar(text("SELECT pg_try_advisory_lock(:id)"), {"id": LOCK_SLA})
        await db.commit()
        if not got:
            return
        try:
            result = await sla_service.scan(db)
            if result.warnings or result.escalations or result.reminders or result.silent_flagged:
                log.info("SLA check: %s open scanned, %s warnings, %s escalations, %s reminders, %s silent flagged",
                         result.scanned, result.warnings, result.escalations, result.reminders,
                         result.silent_flagged)
        finally:
            await db.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_SLA})
            await db.commit()


async def sync_flags() -> None:
    async with get_sessionmaker()() as db:
        await feature_flags.push_to_opa(db)


async def sync_policy() -> None:
    """Extension 01: OPA always holds the ACTIVE policy snapshot (also after an OPA restart)."""
    async with get_sessionmaker()() as db:
        await policy_updates.push_to_opa(db)


async def warm_backup() -> None:
    await inference_gateway.warm_backup()


async def cleanup() -> None:
    async with get_sessionmaker()() as db:
        await rate_limit.cleanup(db)


def build_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(audit_checkpoint, "interval", minutes=5, id="audit_checkpoint", max_instances=1)
    scheduler.add_job(reap_jobs, "interval", seconds=30, id="reap_jobs", max_instances=1)
    scheduler.add_job(cleanup, "interval", hours=1, id="cleanup", max_instances=1)
    scheduler.add_job(embed_missing, "interval", minutes=1, id="embed_missing", max_instances=1,
                      next_run_time=datetime.now(UTC) + timedelta(seconds=20))
    scheduler.add_job(sla_check, "interval", minutes=10, id="sla_check", max_instances=1,
                      next_run_time=datetime.now(UTC) + timedelta(seconds=30))
    scheduler.add_job(sync_flags, "interval", seconds=30, id="sync_flags", max_instances=1,
                      next_run_time=datetime.now(UTC) + timedelta(seconds=3))
    scheduler.add_job(sync_policy, "interval", seconds=30, id="sync_policy", max_instances=1,
                      next_run_time=datetime.now(UTC) + timedelta(seconds=4))
    scheduler.add_job(warm_backup, "interval", minutes=5, id="warm_backup", max_instances=1,
                      next_run_time=datetime.now(UTC) + timedelta(seconds=10))
    scheduler.add_job(voice_cleanup, "interval", hours=1, id="voice_retention", max_instances=1,
                      next_run_time=datetime.now(UTC) + timedelta(seconds=40))
    return scheduler
