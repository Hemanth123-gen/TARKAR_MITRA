"""Memory/RAG Agent: retrieves similar past cases as EVIDENCE for the officer and the confidence score."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.memory import service
from app.agents.result import AgentResult


async def run(db: AsyncSession, *, record_type: str, record_id: str, text: str, embedding: list[float] | None,
              category_id: str | None) -> AgentResult:
    found = await service.similar_cases(db, text, embedding)
    rag = service.rag_agreement(category_id, found["vector_hits"]) if category_id else None
    kw = service.keyword_fit(category_id, found["keyword_categories"]) if category_id else None
    ids = [c["case_id"] for c in found["cases"]]
    return AgentResult(
        agent="memory", action="SIMILAR_CASES_RETRIEVED", record_type=record_type, record_id=record_id,
        summary=f"{len(ids)} similar past cases ({found['mode']}): {', '.join(ids) or 'none'}; "
                f"RAG agreement {rag if rag is not None else 'n/a'}, keyword fit {kw if kw is not None else 'n/a'}",
        confidence=rag, model="bge-m3+pgvector" if found["mode"] == "hybrid" else "keyword",
        output={"similar_cases": found["cases"], "rag_agreement": rag, "keyword_fit": kw,
                # fallback category if the LLM is down: meaning search first, else keywords (None = citizen chooses)
                "rag_prior": (service.majority([c for c, _ in service.relevant_hits(found["vector_hits"])], min_votes=1)
                              or service.majority(found["keyword_categories"], min_votes=2)),
                "vector_hits": found["vector_hits"], "keyword_categories": found["keyword_categories"]},
    )
