"""Requests bge-m3 embeddings (GPU worker or CPU backup) and fills missing vectors in the background."""
from __future__ import annotations

import logging
import re

from sqlalchemy import distinct, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Grievance, GrievanceHistory
from app.services import inference_gateway
from app.services.identity_masking import mask_text

log = logging.getLogger(__name__)
BATCH = 32

# Place names are blanked before comparing meaning: the history sentences all contain a place, so without this
# "Kinwat vet visit" looks similar to "Kinwat health centre". Devanagari spellings of the 16 talukas (mr + hi).
DEVANAGARI_TALUKAS = [
    "नांदेड", "नांदेड़", "अर्धापूर", "अर्धापुर", "मुदखेड", "भोकर", "बिलोली", "देगलूर", "देगलुर", "कंधार", "लोहा",
    "नायगाव", "नायगांव", "हदगाव", "हदगांव", "किनवट", "माहूर", "माहुर", "धर्माबाद", "उमरी", "हिमायतनगर", "मुखेड",
]
_places: dict[str, re.Pattern | list[str]] = {}


async def load_places(db: AsyncSession) -> None:
    """Build the place-name list once from the official history (talukas + localities)."""
    if _places:
        return
    talukas = (await db.scalars(select(distinct(GrievanceHistory.broad_location_taluka)))).all()
    localities = (await db.scalars(select(distinct(GrievanceHistory.broad_location_locality)))).all()
    names = sorted({n.strip() for n in [*talukas, *localities] if n and len(n.strip()) >= 3}, key=len, reverse=True)
    names += [n.replace(" Town", "") for n in names if n.endswith(" Town")]
    _places["latin"] = re.compile(r"\b(" + "|".join(re.escape(n) for n in names) + r")\b", re.IGNORECASE)
    _places["devanagari"] = sorted(DEVANAGARI_TALUKAS, key=len, reverse=True)


def prepare(text: str) -> str:
    """Text actually embedded: personal data masked AND place names blanked."""
    out = mask_text(text)
    if _places:
        out = _places["latin"].sub("[PLACE]", out)
        for name in _places["devanagari"]:
            out = out.replace(name, "[PLACE]")
    return out


async def embed_one(text: str) -> list[float] | None:
    """Embedding of prepared text, or None if no model is available (callers use keyword search)."""
    if not _places:
        from app.database.connection import get_sessionmaker

        async with get_sessionmaker()() as db:
            await load_places(db)
    try:
        vectors, _ = await inference_gateway.embed([prepare(text)])
        return vectors[0]
    except inference_gateway.InferenceUnavailable:
        return None


async def backfill(db: AsyncSession, limit: int = 256) -> int:
    """Embed history cases and tickets that have no vector yet. Safe to run repeatedly."""
    await load_places(db)
    done = 0
    for model, key in ((GrievanceHistory, GrievanceHistory.grievance_id), (Grievance, Grievance.grievance_id)):
        rows = (await db.scalars(select(model).where(model.embedding.is_(None)).order_by(key).limit(limit))).all()
        for start in range(0, len(rows), BATCH):
            chunk = rows[start:start + BATCH]
            try:
                vectors, _ = await inference_gateway.embed([prepare(r.complaint_text) for r in chunk])
            except inference_gateway.InferenceUnavailable as exc:
                log.warning("embedding backfill paused, model unavailable: %s", exc)
                await db.rollback()
                return done
            for row, vector in zip(chunk, vectors, strict=True):
                row.embedding = vector
            await db.commit()
            done += len(chunk)
    if done:
        log.info("embeddings backfilled: %s rows", done)
    return done
