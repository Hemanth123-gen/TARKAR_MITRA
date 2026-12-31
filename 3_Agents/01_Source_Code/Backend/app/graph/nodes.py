"""Wraps agents as graph nodes. Each node uses its own DB session (safe for parallel branches)
and writes one audit row + one trace span per agent step (agents/base.run_step)."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.action import agent as action_agent
from app.agents.base import run_step
from app.agents.duplicate import agent as duplicate_agent
from app.agents.intake import agent as intake_agent
from app.agents.memory import agent as memory_agent
from app.agents.memory import embeddings
from app.agents.memory import service as memory_service
from app.agents.policy import agent as policy_agent
from app.agents.prediction import agent as prediction_agent
from app.core import state_machine as sm
from app.core.unit_of_work import UnitOfWork
from app.database.connection import get_sessionmaker
from app.database.models import Grievance
from app.graph.state import GrievanceState
from app.observability import tracing


async def _grievance(db: AsyncSession, gid: str) -> Grievance:
    g = await db.get(Grievance, gid, populate_existing=True)
    if g is None:
        raise sm.NotFound(gid)
    return g


# ---------------- before the citizen confirms ----------------
async def intake(state: GrievanceState) -> dict:
    text, did, trace = state["text"], state["draft_id"], state.get("trace_id")
    async with get_sessionmaker()() as db:
        emb = await embeddings.embed_one(text)
        mem = await run_step(db, "memory", lambda: memory_agent.run(
            db, record_type="draft", record_id=did, text=text, embedding=emb, category_id=None),
            trace_id=trace, span_input={"draft_id": did})
        res = await run_step(db, "intake", lambda: intake_agent.run(
            db, draft_id=did, text=text, language=state["language"], rag_prior_category=mem.output["rag_prior"]),
            trace_id=trace, span_input={"draft_id": did, "language": state["language"],
                                                "text_length": len(text)})  # never the words (names, places)
    draft = res.output["draft"]
    rag = memory_service.rag_agreement(draft["category_id"], mem.output["vector_hits"])
    kw = memory_service.keyword_fit(draft["category_id"], mem.output["keyword_categories"])
    llm = None if res.output["fallback"] else draft["llm_confidence"]
    return {"draft": draft, "draft_fallback": res.output["fallback"], "intake_model": res.model, "embedding": emb,
            "preview": {"similar_cases": mem.output["similar_cases"], "rag_agreement": rag, "keyword_fit": kw},
            "confidence": memory_service.combined_confidence(llm, rag, kw)}


# ---------------- after the citizen confirms ----------------
async def gate1(state: GrievanceState) -> dict:
    gid, trace = state["grievance_id"], state.get("trace_id")
    async with get_sessionmaker()() as db:
        g = await _grievance(db, gid)
        if g.embedding is None:  # direct submissions arrive without one
            emb = state.get("embedding") or await embeddings.embed_one(g.complaint_text)
            if emb is not None:
                async with UnitOfWork(db):
                    g.embedding = emb
        res = await run_step(db, "policy_gate_1", lambda: policy_agent.gate(
            gid, gate_no=1, category_id=g.category_id, confidence=state.get("llm_confidence"),
            danger_words=list(g.danger_words or []), taluka=g.taluka),
            trace_id=trace, span_input={"grievance_id": gid}, session_id=gid)
        if res.output["outcome"] == "HUMAN_REVIEW":
            await db.rollback()
            await sm.transition(db, gid, sm.Status.HUMAN_REVIEW, sm.Actor(role="AI_SYSTEM", id="policy-agent"),
                                reason=f"Gate 1 lock: {', '.join(res.rule_ids)}",
                                updates={"route_decision": "HUMAN_REVIEW", "route_reasons": res.rule_ids,
                                         "policy_version": res.policy_version},
                                ai=sm.AiContext(agent="policy", model="opa", confidence=res.confidence, trace_id=trace))
    return {"results": {"gate1": res.output["outcome"]}}


async def memory(state: GrievanceState) -> dict:
    gid, trace = state["grievance_id"], state.get("trace_id")
    async with get_sessionmaker()() as db:
        g = await _grievance(db, gid)
        res = await run_step(db, "memory", lambda: memory_agent.run(
            db, record_type="grievance", record_id=gid, text=g.complaint_text,
            embedding=list(g.embedding) if g.embedding is not None else None, category_id=g.category_id),
            trace_id=trace, span_input={"grievance_id": gid}, session_id=gid)
        llm = float(g.llm_confidence) if g.llm_confidence is not None else None
        confidence = memory_service.combined_confidence(llm, res.output["rag_agreement"], res.output["keyword_fit"])
        async with UnitOfWork(db):
            g = await _grievance(db, gid)
            g.similar_cases = res.output["similar_cases"]
            g.rag_agreement, g.keyword_fit = res.output["rag_agreement"], res.output["keyword_fit"]
            g.confidence = confidence
    return {"results": {"memory": {"confidence": confidence}}}


async def duplicate(state: GrievanceState) -> dict:
    gid, trace = state["grievance_id"], state.get("trace_id")
    async with get_sessionmaker()() as db:
        g = await _grievance(db, gid)
        res = await run_step(db, "duplicate", lambda: duplicate_agent.run(db, g), trace_id=trace,
                             span_input={"grievance_id": gid}, session_id=gid)
        async with UnitOfWork(db):
            g = await _grievance(db, gid)
            g.duplicate_candidates = res.output["candidates"]
    return {"results": {"duplicate": {"group_id": res.output["group_id"]}}}


async def prediction(state: GrievanceState) -> dict:
    gid, trace = state["grievance_id"], state.get("trace_id")
    async with get_sessionmaker()() as db:
        g = await _grievance(db, gid)
        res = await run_step(db, "prediction", lambda: prediction_agent.run(db, g), trace_id=trace,
                             span_input={"grievance_id": gid}, session_id=gid)
        async with UnitOfWork(db):
            g = await _grievance(db, gid)
            g.delay_risk, g.delay_risk_basis = res.output["delay_risk"], res.output["basis"]
            g.recurrence = res.output["recurrence"]
    return {"results": {"prediction": {"delay_risk": res.output["delay_risk"]}}}


async def gate2(state: GrievanceState) -> dict:
    gid, trace = state["grievance_id"], state.get("trace_id")
    async with get_sessionmaker()() as db:
        g = await _grievance(db, gid)
        if g.status != sm.Status.SUBMITTED:  # already locked in HUMAN_REVIEW by gate 1
            return {"results": {"gate2": "LOCKED_BY_GATE_1"}}
        confidence = float(g.confidence) if g.confidence is not None else None
        res = await run_step(db, "policy_gate_2", lambda: policy_agent.gate(
            gid, gate_no=2, category_id=g.category_id, confidence=confidence,
            danger_words=list(g.danger_words or []), taluka=g.taluka),
            trace_id=trace, span_input={"grievance_id": gid}, session_id=gid)
        to = sm.Status.ROUTED if res.output["outcome"] == "AI_ROUTE" else sm.Status.HUMAN_REVIEW
        why = ", ".join(res.rule_ids) or "no blocking rule"
        await db.rollback()
        await sm.transition(db, gid, to, sm.Actor(role="AI_SYSTEM", id="policy-agent"),
                            reason=f"Final policy gate: {res.output['outcome']} ({why})",
                            updates={"route_decision": res.output["outcome"], "route_reasons": res.rule_ids,
                                     "policy_version": res.policy_version},
                            ai=sm.AiContext(agent="policy", model="opa", confidence=confidence, trace_id=trace))
    return {"results": {"gate2": res.output["outcome"]}}


async def action(state: GrievanceState) -> dict:
    gid, trace = state["grievance_id"], state.get("trace_id")
    async with get_sessionmaker()() as db:
        g = await _grievance(db, gid)
        await run_step(db, "action", lambda: action_agent.run(db, g, trace), trace_id=trace,
                       span_input={"grievance_id": gid}, session_id=gid)
        g = await _grievance(db, gid)
        # session = ticket ID; only demo tickets get a public trace link (never real citizens)
        tracing.close_trace(trace, session_id=gid, public=bool(g.is_demo))
        return {"final_status": g.status}
