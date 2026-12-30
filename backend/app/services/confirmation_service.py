"""Stores citizen confirmation and resumes the paused workflow.

start_draft()   runs Intake (+ similar-case preview) and PAUSES, waiting for the citizen.
confirm_draft() saves the confirmed ticket, then resumes the workflow with the ticket ID only. If the complaint
                also names problems for OTHER departments (max 2) and the citizen kept them, each becomes a linked
                part ticket (parent_grievance_id = main ticket) with its own department, SLA and full agent run.
submit_direct() for complaints that are already confirmed (typed form, walk-in): runs from gate 1.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, replace

from langgraph.types import Command
from sqlalchemy import text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.intake.schemas import scan_danger_words
from app.agents.memory import embeddings
from app.core import job_queue, problem_words
from app.core.unit_of_work import UnitOfWork
from app.database.models import Category, Grievance, IdempotencyKey, VoiceRecording
from app.graph.workflow import get_workflow
from app.observability import langfuse as lf
from app.observability import tracing
from app.services import grievance_service as svc

log = logging.getLogger(__name__)


class DraftError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code, self.detail = status_code, detail


@dataclass
class DraftView:
    draft_id: str
    draft: dict
    confidence: float
    fallback: bool
    similar_cases: list[dict]
    model: str | None
    text: str = ""

    @property
    def needs_detail(self) -> bool:
        return problem_words.needs_detail(self.text, self.draft.get("llm_confidence"), self.fallback)

    @property
    def needs_category_choice(self) -> bool:
        return problem_words.needs_category_choice(self.text, self.draft.get("llm_confidence"), self.fallback)


def _config(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


async def start_draft(text: str, language: str, channel: str) -> DraftView:
    draft_id = uuid.uuid4().hex
    wf = await get_workflow()
    state = await wf.ainvoke({"draft_id": draft_id, "trace_id": tracing.new_trace_id(), "text": text,
                              "language": language, "channel": channel, "results": {}}, _config(draft_id))
    lf.flush()
    return DraftView(draft_id, state["draft"], state["confidence"], state["draft_fallback"],
                     state["preview"]["similar_cases"], state.get("intake_model"), text)


async def add_spoken_details(draft_id: str, text: str, fields: dict) -> None:
    """Voice: the AI wrote the draft from the problem while taluka / village / since-when were still being asked.
    Add those answers to the waiting draft, so the ticket gets them (and the full spoken text) on confirm."""
    wf = await get_workflow()
    config = _config(draft_id)
    snapshot = await wf.aget_state(config)
    if not snapshot.values or "wait_confirm" not in (snapshot.next or ()):
        return
    draft = {**snapshot.values["draft"], **{k: v for k, v in fields.items() if v}}
    await wf.aupdate_state(config, {"text": text, "draft": draft}, as_node="intake")


@dataclass
class PartCreated:
    grievance_id: str
    category_id: str
    department_id: str | None
    tracking_link: str | None


async def confirm_draft(db: AsyncSession, draft_id: str, *, edits: dict, citizen: dict,
                        keep_other_issues: list[str] | None = None,
                        answers: dict | None = None) -> tuple[svc.SubmitResult, str, list[PartCreated]]:
    wf = await get_workflow()
    snapshot = await wf.aget_state(_config(draft_id))
    if not snapshot.values or "wait_confirm" not in (snapshot.next or ()):
        raise DraftError(404, "Draft not found, expired or already confirmed")
    values = snapshot.values
    draft = dict(values["draft"])
    if not edits.get("category_id") and problem_words.needs_category_choice(
            values["text"], draft.get("llm_confidence"), bool(values.get("draft_fallback"))):
        raise DraftError(422, "Please choose the complaint category (the AI could not suggest one reliably)")
    offered = {o["category_id"]: o for o in draft.get("other_issues") or []}
    keep = list(offered) if keep_other_issues is None else list(dict.fromkeys(keep_other_issues))
    if any(c not in offered for c in keep):
        raise DraftError(422, "keep_other_issues may only contain the other problems shown in the draft")
    # One confirmation per draft, even with double-clicks or two tabs.
    try:
        async with UnitOfWork(db):
            db.add(IdempotencyKey(key=f"draft-confirm:{draft_id}", scope="draft.confirm", request_hash=draft_id,
                                  response_status=201, response_body={}))
    except IntegrityError as exc:
        raise DraftError(409, "This draft was already confirmed") from exc
    edited_category = edits.get("category_id") and edits["category_id"] != draft["category_id"]
    # If the citizen corrected the category, the LLM's own confidence no longer applies.
    llm_conf = None if (edited_category or values.get("draft_fallback")) else draft["llm_confidence"]
    data = svc.SubmitInput(
        name=citizen.get("name"), mobile=citizen.get("mobile"), email=citizen.get("email"),
        channel=values.get("channel", "TEXT"), language=values["language"], complaint_text=values["text"],
        category_id=edits.get("category_id") or draft["category_id"],
        taluka=edits.get("taluka", draft.get("taluka")), locality=edits.get("locality", draft.get("locality")),
        summary=draft.get("summary_en") or None, severity=draft["severity"], urgency=draft["urgency"],
        people_affected=draft["people_affected"], vulnerability=draft["vulnerability"],
        sentiment=draft["sentiment"], danger_words=draft["danger_words"], confidence=llm_conf,
        answers=dict(answers or {}),
    )
    if keep and await _any_sensitive(db, [data.category_id, *keep]):
        # one problem is confidential (e.g. women safety): the citizen's full words stay ONLY on the confidential
        # ticket; every ordinary ticket carries just its own one-sentence summary, so a sanitation or
        # electricity officer never reads about the harassment
        if not await _is_sensitive(db, data.category_id) and data.summary:
            data = replace(data, complaint_text=data.summary, danger_words=scan_danger_words(data.summary))
        hide_words = True
    else:
        hide_words = False
    if keep and data.summary:
        # several problems in one complaint: index the MAIN ticket by its own problem, not the whole text,
        # so its similar cases and duplicate checks are about that problem only (parts do the same)
        data.embedding = await embeddings.embed_one(data.summary)
    created = await svc.create_ticket(db, data, trace_id=values.get("trace_id"))
    gid = created.grievance.grievance_id
    if data.channel == "VOICE":  # the encrypted voice turns now belong to this ticket (30-day retention)
        async with UnitOfWork(db):
            await db.execute(update(VoiceRecording).where(VoiceRecording.draft_id == draft_id)
                             .values(grievance_id=gid))
    full = replace(data, complaint_text=values["text"], danger_words=draft["danger_words"])
    parts = await _create_parts(db, full, gid, [offered[c] for c in keep], main_category=data.category_id,
                                own_words_only=hide_words)
    await db.rollback()
    final = await wf.ainvoke(Command(resume={"grievance_id": gid, "llm_confidence": llm_conf}), _config(draft_id))
    lf.flush()
    await db.refresh(created.grievance)  # the rollback above expired it; the API reads it after this
    return created, final.get("final_status") or created.grievance.status, parts


async def _is_sensitive(db: AsyncSession, category_id: str) -> bool:
    cat = await db.get(Category, category_id)
    return bool(cat and (cat.sensitive or cat.identity_hiding))


async def _any_sensitive(db: AsyncSession, category_ids: list[str]) -> bool:
    for c in category_ids:
        if await _is_sensitive(db, c):
            return True
    return False


async def _create_parts(db: AsyncSession, main: svc.SubmitInput, parent_id: str, issues: list[dict],
                        main_category: str, own_words_only: bool = False) -> list[PartCreated]:
    """One linked ticket per extra problem, each queued for the full agent workflow (own department, SLA,
    duplicate check, policy gates). Same citizen words; the part's own summary + embedding. If the citizen
    changed the main category to the same department as a part, that part is skipped (no double ticket)."""
    out: list[PartCreated] = []
    if not issues:
        return out
    main_cat = await db.get(Category, main_category)
    used = {main_cat.responsible_department_id if main_cat else None}
    for issue in issues:
        cat = await db.get(Category, issue["category_id"])
        if cat is None or cat.responsible_department_id in used:
            continue
        used.add(cat.responsible_department_id)
        try:
            emb = await embeddings.embed_one(issue["summary_en"])
            text, words = main.complaint_text, main.danger_words
            if own_words_only and not (cat.sensitive or cat.identity_hiding):
                # a confidential part exists: ordinary parts get only their own summary (and its danger words)
                text, words = issue["summary_en"], scan_danger_words(issue["summary_en"])
            part = replace(main, category_id=cat.category_id, summary=issue["summary_en"], complaint_text=text,
                           danger_words=words,
                           confidence=issue["llm_confidence"], parent_grievance_id=parent_id, embedding=emb)
            trace_id = tracing.new_trace_id()
            async with UnitOfWork(db):
                created = await svc.create_ticket(db, part, trace_id=trace_id)
                g = created.grievance
                await job_queue.enqueue(db, "run_workflow", {"grievance_id": g.grievance_id,
                                                             "llm_confidence": issue["llm_confidence"],
                                                             "trace_id": trace_id},
                                        priority=job_queue.priority_for(g.sensitive, g.priority))
        except Exception:  # noqa: BLE001 - one failed part must never stop the main ticket or the other part
            log.exception("linked part (%s) of %s could not be created", issue["category_id"], parent_id)
            await db.rollback()
            continue
        out.append(PartCreated(g.grievance_id, g.category_id, g.department_id, created.tracking_link))
    return out


async def submit_direct(db: AsyncSession, data: svc.SubmitInput) -> tuple[svc.SubmitResult, str]:
    trace_id = tracing.new_trace_id()
    created = await svc.create_ticket(db, data, trace_id=trace_id)
    gid = created.grievance.grievance_id
    await db.rollback()
    wf = await get_workflow()
    final = await wf.ainvoke({"grievance_id": gid, "llm_confidence": data.confidence, "trace_id": trace_id,
                              "results": {}}, _config(f"direct-{gid}"))
    lf.flush()
    return created, final.get("final_status") or (await db.get(Grievance, gid)).status


async def submit_queued(db: AsyncSession, data: svc.SubmitInput) -> svc.SubmitResult:
    """Typed form / walk-in / API: save the ticket + receipt AND queue the agent run in ONE transaction, then
    answer at once. The job runner routes it within seconds (sensitive and critical first). Under heavy load
    complaints wait in the queue instead of slowing everyone down, and none is ever dropped."""
    trace_id = tracing.new_trace_id()
    async with UnitOfWork(db):
        created = await svc.create_ticket(db, data, trace_id=trace_id)
        g = created.grievance
        await job_queue.enqueue(db, "run_workflow", {"grievance_id": g.grievance_id, "llm_confidence": data.confidence,
                                                     "trace_id": trace_id},
                                priority=job_queue.priority_for(g.sensitive, g.priority))
    return created


async def review_failed_routing(db: AsyncSession) -> int:
    """D1: a case whose routing job failed MAX_ATTEMPTS times (the job is in the human queue) must not wait at
    SUBMITTED unseen. Send it to HUMAN_REVIEW so an officer routes it (fail safe, normal status path)."""
    from app.core import state_machine as sm  # imported here: the state machine imports the policy agent

    gids = (await db.execute(text(
        "SELECT g.grievance_id FROM grievances g WHERE g.status = 'SUBMITTED' "
        "AND EXISTS (SELECT 1 FROM job_queue j WHERE j.job_type = 'run_workflow' AND j.status = 'HUMAN' "
        "            AND j.payload->>'grievance_id' = g.grievance_id) "
        "AND NOT EXISTS (SELECT 1 FROM job_queue j WHERE j.job_type = 'run_workflow' "
        "                AND j.status IN ('QUEUED', 'RUNNING') AND j.payload->>'grievance_id' = g.grievance_id) "
        "ORDER BY g.created_at LIMIT 50"))).scalars().all()
    await db.rollback()
    moved = 0
    for gid in gids:
        try:
            await sm.transition(db, gid, sm.Status.HUMAN_REVIEW, sm.Actor(role="AI_SYSTEM", id="job-queue"),
                                reason="Automatic routing failed 3 times: an officer must route this case",
                                ai=sm.AiContext(agent="job-queue"))
            moved += 1
        except (sm.TransitionDenied, sm.VersionConflict, sm.NotFound) as exc:
            log.info("routing failed for %s; not moved to review (%s)", gid, type(exc).__name__)
            await db.rollback()
    return moved


async def run_queued_workflow(db: AsyncSession, payload: dict) -> dict:
    """Job handler: the same agent workflow as submit_direct, from gate 1. Safe to retry (the state machine
    refuses repeated transitions; gate 2 skips tickets already locked by gate 1)."""
    gid = payload["grievance_id"]
    g = await db.get(Grievance, gid)
    if g is None:
        return {"skipped": "ticket not found"}
    if g.status != "SUBMITTED":
        return {"skipped": f"already {g.status}"}
    await db.rollback()
    wf = await get_workflow()
    final = await wf.ainvoke({"grievance_id": gid, "llm_confidence": payload.get("llm_confidence"),
                              "trace_id": payload.get("trace_id"), "results": {}}, _config(f"direct-{gid}"))
    lf.flush()
    return {"grievance_id": gid, "final_status": final.get("final_status")}
