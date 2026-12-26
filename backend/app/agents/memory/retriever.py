"""Hybrid search (vector + keyword) in pgvector over past cases. Results are evidence, never the decision."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.identity_masking import mask_text


@dataclass
class Case:
    case_id: str
    category_id: str
    taluka: str | None
    status: str
    similarity: float | None  # cosine similarity 0..1 (vector hits only)
    snippet: str
    source: str  # "vector" | "keyword"


async def vector_search(db: AsyncSession, embedding: list[float], k: int = 5) -> list[Case]:
    rows = await db.execute(
        text(
            """
            SELECT grievance_id, category_id, broad_location_taluka, status, complaint_text,
                   1 - (embedding <=> CAST(:q AS vector)) AS sim
            FROM grievance_history WHERE embedding IS NOT NULL
            ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k
            """
        ),
        {"q": str(embedding), "k": k},
    )
    return [Case(r.grievance_id, r.category_id, r.broad_location_taluka, r.status, round(float(r.sim), 3),
                 mask_text(r.complaint_text)[:160], "vector") for r in rows]


async def keyword_search(db: AsyncSession, query: str, k: int = 5) -> list[Case]:
    rows = await db.execute(
        text(
            """
            SELECT grievance_id, category_id, broad_location_taluka, status, complaint_text,
                   ts_rank(search_tsv, q) AS rank
            FROM grievance_history, plainto_tsquery('simple', :query) AS q
            WHERE search_tsv @@ q ORDER BY rank DESC LIMIT :k
            """
        ),
        {"query": query[:500], "k": k},
    )
    return [Case(r.grievance_id, r.category_id, r.broad_location_taluka, r.status, None,
                 mask_text(r.complaint_text)[:160], "keyword") for r in rows]


def merge(vector_hits: list[Case], keyword_hits: list[Case], k: int = 5) -> list[Case]:
    """Reciprocal-rank fusion of both lists; vector similarity kept for display."""
    scores: dict[str, float] = {}
    by_id: dict[str, Case] = {}
    for hits in (vector_hits, keyword_hits):
        for rank, case in enumerate(hits):
            scores[case.case_id] = scores.get(case.case_id, 0) + 1 / (60 + rank)
            by_id.setdefault(case.case_id, case)
    return [by_id[cid] for cid in sorted(scores, key=scores.get, reverse=True)[:k]]
