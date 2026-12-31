"""Memory service: similar past cases + agreement scores used in the confidence formula."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.memory import retriever
from app.config import get_settings
from app.security import injection


def _labelled(case: retriever.Case) -> dict:
    found = injection.codes(case.snippet)
    return {**asdict(case), **({"instructions_ignored": found} if found else {})}


async def similar_cases(db: AsyncSession, text: str, embedding: list[float] | None) -> dict:
    vector_hits = await retriever.vector_search(db, embedding) if embedding is not None else []
    keyword_hits = await retriever.keyword_search(db, text)
    merged = retriever.merge(vector_hits, keyword_hits)
    return {
        # Extension 02: a past case that contains orders is still only evidence; it is labelled, never obeyed
        "cases": [_labelled(c) for c in merged],
        "vector_categories": [c.category_id for c in vector_hits],
        "vector_hits": [(c.category_id, c.similarity) for c in vector_hits],
        "keyword_categories": [c.category_id for c in keyword_hits],
        "mode": "hybrid" if vector_hits else "keyword-only",
    }


def majority(categories: list[str], min_votes: int) -> str | None:
    if not categories:
        return None
    cat, votes = Counter(categories).most_common(1)[0]
    return cat if votes >= min_votes else None


def relevant_hits(vector_hits: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """Only real evidence: similarity >= floor AND close to the best match. Weak matches usually share just a
    place name (e.g. 'Loha', 'Vazirabad'), not the problem."""
    if not vector_hits:
        return []
    s = get_settings()
    top = max(sim for _, sim in vector_hits)
    cut = max(s.rag_min_similarity, top - s.rag_margin)
    return [(cat, sim) for cat, sim in vector_hits if sim >= cut]


def rag_agreement(category_id: str, vector_hits: list[tuple[str, float]]) -> float | None:
    """Share of the RELEVANT similar past cases with the same category. None = no evidence (not 'disagree')."""
    hits = relevant_hits(vector_hits)
    if not hits:
        return None
    return round(sum(cat == category_id for cat, _ in hits) / len(hits), 3)


def keyword_fit(category_id: str, keyword_categories: list[str]) -> float | None:
    """Rule fit from the keyword prior. None when keywords give no clear signal (e.g. Marathi text vs
    English history), so Marathi/Hindi speakers are NOT penalised for the language of the history data."""
    prior = majority(keyword_categories, min_votes=3)
    if prior is None:
        return None
    return 1.0 if prior == category_id else 0.0


def combined_confidence(llm: float | None, rag: float | None, keyword: float | None) -> float:
    """Plan: average of LLM agreement, RAG agreement and rule fit (only the parts that exist).

    D2: keywords alone are never enough. With the AI down there is no LLM answer and no embedding (so no RAG);
    the keywords also picked the fallback category, so they would only be agreeing with themselves. Then the
    confidence is 0 and OPA sends the case to a human (R-LOW-CONFIDENCE)."""
    if llm is None and rag is None:
        return 0.0
    parts = [p for p in (llm, rag, keyword) if p is not None]
    return round(sum(parts) / len(parts), 3) if parts else 0.0
