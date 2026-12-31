"""Semantic + metadata similarity: meaning (bge-m3 cosine) + same taluka + inside the time window."""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def candidates(db: AsyncSession, *, grievance_id: str, embedding: list[float], taluka: str | None,
                     window_hours: int, min_similarity: float, k: int = 5) -> list[dict]:
    """Open tickets (not this one) from the last `window_hours`, same taluka when known, most similar first."""
    rows = await db.execute(
        text(
            """
            SELECT grievance_id, category_id, taluka, locality, status,
                   1 - (embedding <=> CAST(:q AS vector)) AS sim
            FROM grievances
            WHERE grievance_id <> :gid AND embedding IS NOT NULL AND status <> 'CLOSED'
              AND created_at >= now() - make_interval(hours => :hours)
              AND (CAST(:taluka AS text) IS NULL OR taluka = :taluka)
              AND 1 - (embedding <=> CAST(:q AS vector)) >= :min_sim
            ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k
            """
        ),
        {"q": str(embedding), "gid": grievance_id, "hours": window_hours, "taluka": taluka,
         "min_sim": min_similarity, "k": k},
    )
    return [{"grievance_id": r.grievance_id, "category_id": r.category_id, "taluka": r.taluka,
             "locality": r.locality, "status": r.status, "similarity": round(float(r.sim), 3)} for r in rows]
