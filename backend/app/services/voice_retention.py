"""Privacy-notice promise: voice recordings are deleted after 30 days. Runs hourly (scheduler) and is audited.

Uses the business clock, so the demo clock can show the deletion live (move the clock 31 days forward).
"""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_now
from app.core.unit_of_work import UnitOfWork
from app.database.models import VoiceRecording

RETENTION_DAYS = 30


async def purge(db: AsyncSession) -> int:
    cutoff = await business_now(db) - timedelta(days=RETENTION_DAYS)
    async with UnitOfWork(db) as uow:
        result = await db.execute(delete(VoiceRecording).where(VoiceRecording.created_at < cutoff))
        removed = result.rowcount or 0
        if removed:
            await uow.audit(actor_type="SYSTEM", actor_id="voice-retention", action="VOICE_RECORDINGS_DELETED",
                            record_type="voice_recordings", record_id=f"before-{cutoff:%Y-%m-%d}",
                            summary=f"{removed} voice recording(s) older than {RETENTION_DAYS} days deleted "
                                    "(privacy notice)")
    return removed
