"""Runs queued background AI jobs (Postgres queue, SKIP LOCKED): sensitive/critical first; after 3 failed tries a job
goes to the HUMAN queue, never dropped. Several API copies can run this safely at once."""
from __future__ import annotations

import asyncio
import logging
import socket

from app.agents.duplicate import llm_check
from app.core import job_queue
from app.database.connection import get_sessionmaker
from app.services import confirmation_service
from app.services.inference_gateway import InferenceUnavailable

log = logging.getLogger(__name__)
WORKER_ID = f"api-{socket.gethostname()}"[:64]
HANDLERS = {
    "run_workflow": lambda db, p: confirmation_service.run_queued_workflow(db, p),
    "duplicate_llm_check": lambda db, p: llm_check.check(db, p["grievance_id"], p.get("candidates") or []),
}
RUNNERS = 4  # parallel job loops per API copy; SKIP LOCKED gives every job to exactly one loop


async def process_one() -> bool:
    async with get_sessionmaker()() as db:
        async with db.begin():
            job = await job_queue.claim(db, WORKER_ID, list(HANDLERS), timeout_seconds=120)
        if job is None:
            return False
        job_id, job_type, payload = job.id, job.job_type, dict(job.payload)
    async with get_sessionmaker()() as db:
        try:
            result = await HANDLERS[job_type](db, payload)
            error = None
        except InferenceUnavailable as exc:
            result, error = None, f"no model available: {exc}"
        except Exception as exc:  # noqa: BLE001 - recorded on the job; the job retries then goes to humans
            log.exception("job %s (%s) failed", job_id, job_type)
            result, error = None, f"{type(exc).__name__}"
    async with get_sessionmaker()() as db, db.begin():
        from app.database.models import Job

        job = await db.get(Job, job_id, with_for_update=True)
        if error is None:
            await job_queue.complete(db, job, result or {})
        else:
            await job_queue.fail(db, job, error)
    return True


async def run_forever(stop: asyncio.Event) -> None:
    await asyncio.gather(*(_loop(stop) for _ in range(RUNNERS)))


async def _loop(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            busy = await process_one()
        except Exception:  # noqa: BLE001 - keep the runner alive (e.g. database restarting)
            log.exception("job runner error")
            busy = False
        if not busy:
            try:
                await asyncio.wait_for(stop.wait(), timeout=0.5)
            except TimeoutError:
                pass
