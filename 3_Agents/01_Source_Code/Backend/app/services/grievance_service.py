"""Grievance lifecycle. Every change goes through the Government Core (state_machine / UnitOfWork)."""
from __future__ import annotations

import json
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.policy import service as policy
from app.config import get_settings
from app.core import state_machine as sm
from app.core.clock import business_now, utc_now
from app.core.unit_of_work import UnitOfWork
from app.database.models import (
    Category,
    Citizen,
    Department,
    Grievance,
    GrievanceStatusHistory,
    StaffUser,
    TrackingLink,
)
from app.escalation import service as escalation
from app.policy_updates import service as policy_updates
from app.security import encryption, injection, passwords, tracking_links
from app.services import identity_masking, priority_service

PUBLIC_STATUS_LABEL = {
    "SUBMITTED": "Received", "ROUTED": "Sent to department", "HUMAN_REVIEW": "Under officer review",
    "ASSIGNED": "Assigned to officer", "IN_PROGRESS": "Work in progress", "RESOLVED": "Resolved - please confirm",
    "CLOSED": "Closed", "REOPENED": "Reopened",
}


class ServiceError(Exception):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code, self.detail = status_code, detail


@dataclass
class SubmitInput:
    """A draft the citizen has CONFIRMED (from the Intake agent or typed)."""
    name: str | None
    mobile: str | None
    channel: str
    language: str
    complaint_text: str
    category_id: str
    taluka: str | None = None
    locality: str | None = None
    summary: str | None = None
    severity: int | None = None
    urgency: int | None = None
    people_affected: int | None = None
    vulnerability: bool = False
    sentiment: str | None = None
    danger_words: list[str] = field(default_factory=list)
    confidence: float | None = None
    email: str | None = None
    is_demo: bool = False
    parent_grievance_id: str | None = None  # set on the linked part tickets of a multi-department complaint
    embedding: list[float] | None = None    # part tickets: embedding of the part's own summary
    answers: dict = field(default_factory=dict)  # Extension 01: answers to the active policy's intake questions


@dataclass
class SubmitResult:
    grievance: Grievance
    tracking_link: str | None
    backup_pin: str | None
    route_reasons: list[str]


def _secret_payload(values: dict) -> str:
    """Secrets inside queued messages (tracking link, OTP, PIN) are stored encrypted until sent."""
    return encryption.encrypt(json.dumps(values, ensure_ascii=False))


def queue_citizen_message(uow: UnitOfWork, *, citizen_id: uuid.UUID | None, grievance_id: str, template: str,
                          language: str, values: dict, key: str, includes_details: bool = False,
                          email: str | None = None) -> None:
    """E-mail to the citizen (their saved address), or to `email` when there is no citizen record (walk-in
    without a mobile number). The address travels encrypted."""
    uow.outbox("notify.citizen", grievance_id, {
        "citizen_id": str(citizen_id) if citizen_id else None, "template": template, "language": language,
        "values_enc": _secret_payload(values), "includes_details": includes_details,
        "email_enc": encryption.encrypt(email.strip().lower()) if email and not citizen_id else None,
    }, idempotency_key=key)


async def _next_grievance_id(db: AsyncSession) -> str:
    number = await db.scalar(text("SELECT nextval('grievance_number_seq')"))
    return f"GRV-{number:05d}"


async def _find_or_create_citizen(db: AsyncSession, name: str, mobile: str, language: str,
                                  email: str | None) -> Citizen:
    normalized = encryption.normalize_mobile(mobile)
    lookup = encryption.lookup_hash(normalized)
    citizen = await db.scalar(select(Citizen).where(Citizen.mobile_lookup == lookup))
    if citizen is None:
        citizen = Citizen(name_enc=encryption.encrypt(name.strip()), mobile_enc=encryption.encrypt(normalized),
                          mobile_lookup=lookup, preferred_language=language)
        db.add(citizen)
        await db.flush()
    else:
        citizen.name_enc = encryption.encrypt(name.strip())
        citizen.preferred_language = language
    if email:
        citizen.email_enc = encryption.encrypt(email.strip().lower())  # the latest address the citizen typed
    return citizen


async def create_ticket(db: AsyncSession, data: SubmitInput, trace_id: str | None = None) -> SubmitResult:
    """Save a CONFIRMED complaint as SUBMITTED (+ receipt). The agent workflow then runs the policy gates."""
    category = await db.get(Category, data.category_id)
    if category is None:
        raise ServiceError(422, "Unknown category_id; choose one of the 30 official categories")
    if data.channel != "WALK_IN" and not (data.name and data.mobile):
        raise ServiceError(422, "Name and mobile number are required")
    priority = priority_service.compute(
        severity=data.severity, urgency=data.urgency, people_affected=data.people_affected,
        vulnerability=data.vulnerability, danger_words=data.danger_words, default_priority=category.default_priority,
    )
    token = pin = None
    async with UnitOfWork(db) as uow:
        citizen = None
        if data.mobile:
            citizen = await _find_or_create_citizen(db, data.name or "", data.mobile, data.language, data.email)
        gid = await _next_grievance_id(db)
        now_business = await business_now(db)
        g = Grievance(
            grievance_id=gid, citizen_id=citizen.id if citizen else None, channel=data.channel,
            language=data.language, complaint_text=data.complaint_text.strip(), summary=data.summary,
            category_id=category.category_id, department_id=category.responsible_department_id,
            taluka=data.taluka, locality=data.locality, status=sm.Status.SUBMITTED, priority=priority.level,
            priority_score=priority.score, severity=data.severity, urgency=data.urgency,
            people_affected=data.people_affected, vulnerability=data.vulnerability, sentiment=data.sentiment,
            danger_words=data.danger_words, sensitive=category.sensitive, identity_hiding=category.identity_hiding,
            confidence=data.confidence, sla_due_at=now_business + timedelta(days=category.sla_days),
            is_demo=data.is_demo, version=1, escalation_level=0, citizen_confirmed_resolution=False,
            route_reasons=[], llm_confidence=data.confidence, trace_id=trace_id,
            similar_cases=[], duplicate_candidates=[], recurrence=False,
            parent_grievance_id=data.parent_grievance_id, embedding=data.embedding,
        )
        if data.channel == "WALK_IN" and not data.mobile:
            pin = f"{secrets.randbelow(1_000_000):06d}"
            g.backup_pin_hash = passwords.hash_secret(pin)
        # Extension 01: the ACTIVE policy decides department, deadline (local rules), review and the intake
        # questions; the answers are kept and anything missing is flagged for a follow-up (never blocks filing)
        g.answers = dict(data.answers or {})
        policy_updates.apply_rules(g, await policy_updates.active(db), submitted=now_business)
        # Extension 02: orders written inside the complaint ("give me admin access", "close this case") are only
        # labelled for the officer and logged; the real problem is filed as normal and nothing they ask is done
        found = injection.scan(g.complaint_text)
        g.injection_flags = [f.code for f in found]
        db.add(g)
        await db.flush()
        if found:
            await uow.audit(actor_type="SYSTEM", actor_id="intake", action="INSTRUCTIONS_IGNORED",
                            record_type="grievance", record_id=gid,
                            summary="Instructions inside the complaint were kept as text and not followed: "
                                    f"{injection.explain(found)}. No permission, role, status or rule was changed; "
                                    "the complaint itself is processed as normal.", trace_id=trace_id)
        uow.status_history(gid, None, sm.Status.SUBMITTED, actor_type="CITIZEN",
                           actor_id=str(citizen.id) if citizen else None, reason="Citizen confirmed the complaint",
                           rule_ids=[])
        await uow.audit(actor_type="CITIZEN", actor_id=str(citizen.id) if citizen else None,
                        action="GRIEVANCE_SUBMITTED", record_type="grievance", record_id=gid,
                        summary=f"Confirmed complaint via {data.channel} ({data.language}); category "
                                f"{category.category_id}; priority {priority.level} ({priority.explanation})"
                                + (f"; linked part of {data.parent_grievance_id}" if data.parent_grievance_id else ""),
                        trace_id=trace_id)
        if citizen:
            token, token_hash = tracking_links.new_token()
            db.add(TrackingLink(token_hash=token_hash, grievance_id=gid,
                                expires_at=utc_now() + timedelta(days=365)))
            queue_citizen_message(uow, citizen_id=citizen.id, grievance_id=gid, template="receipt",
                                  language=data.language, values={"gid": gid, "link": tracking_links.link_for(token)},
                                  key=f"{gid}:receipt")
        elif data.email and pin:  # walk-in without a mobile: receipt + PIN by e-mail
            queue_citizen_message(uow, citizen_id=None, grievance_id=gid, template="walkin_pin",
                                  language=data.language, values={"gid": gid, "pin": pin}, key=f"{gid}:receipt",
                                  email=data.email)

    return SubmitResult(g, tracking_links.link_for(token) if token else None, pin, [])


# ---------------- citizen side ----------------
async def grievance_by_tracking_token(db: AsyncSession, token: str) -> Grievance | None:
    link = await db.scalar(select(TrackingLink).where(TrackingLink.token_hash == tracking_links.hash_token(token)))
    if link is None or link.revoked_at is not None or link.expires_at <= utc_now():
        return None
    return await db.get(Grievance, link.grievance_id)


async def grievance_by_pin(db: AsyncSession, grievance_id: str, pin: str) -> Grievance | None:
    g = await db.get(Grievance, grievance_id)
    ok = passwords.verify_secret(g.backup_pin_hash if g else None, pin)
    return g if ok else None


async def linked_tickets(db: AsyncSession, g: Grievance) -> list[Grievance]:
    """The other tickets made from the same complaint (main ticket + its parts), excluding g itself."""
    root = g.parent_grievance_id or g.grievance_id
    rows = (await db.scalars(select(Grievance).where(
        (Grievance.grievance_id == root) | (Grievance.parent_grievance_id == root))
        .order_by(Grievance.grievance_id))).all()
    return [r for r in rows if r.grievance_id != g.grievance_id]


async def public_view(db: AsyncSession, g: Grievance) -> dict:
    """What a citizen sees: status only, no personal data, no officer names."""
    category = await db.get(Category, g.category_id)
    department = await db.get(Department, g.department_id) if g.department_id else None
    query = (select(GrievanceStatusHistory).where(GrievanceStatusHistory.grievance_id == g.grievance_id)
             .order_by(GrievanceStatusHistory.id))
    history = (await db.scalars(query)).all()
    linked = []
    for other in await linked_tickets(db, g):
        dept = await db.get(Department, other.department_id) if other.department_id else None
        linked.append({"grievance_id": other.grievance_id, "department": dept.department_name if dept else None,
                       "status": other.status, "status_label": PUBLIC_STATUS_LABEL[other.status],
                       "is_main": other.parent_grievance_id is None})
    done = {"RESOLVED", "CLOSED"}
    family = [g.status, *(x["status"] for x in linked)]
    return {
        "grievance_id": g.grievance_id, "status": g.status, "status_label": PUBLIC_STATUS_LABEL[g.status],
        "category": category.category if category else None,
        "subcategory": None if g.sensitive else (category.subcategory if category else None),
        "department": department.department_name if department else None,
        "submitted_at": g.created_at, "sla_due_at": g.sla_due_at, "can_confirm_resolution": g.status == "RESOLVED",
        "can_dispute": g.status in ("RESOLVED", "CLOSED"),
        "timeline": [{"status": h.to_status, "label": PUBLIC_STATUS_LABEL[h.to_status], "at": h.created_at}
                     for h in history],
        # one complaint for several departments: every part and the overall progress
        "linked_tickets": linked,
        "overall_progress": (f"{sum(s in done for s in family)} of {len(family)} parts resolved"
                             if linked else None),
        # Extension 01: questions the active local rules still need answered (no personal data in them)
        "questions": await _open_questions(db, g),
    }


async def _open_questions(db: AsyncSession, g: Grievance) -> list[dict]:
    need = [*(g.missing_fields or []), *(g.invalid_fields or [])]
    if not need or g.status in ("RESOLVED", "CLOSED"):
        return []
    snap = await policy_updates.active(db)
    return [{"field_id": f, "invalid": f in (g.invalid_fields or []), **snap.fields[f]} for f in need
            if f in snap.fields]


async def answer_questions(db: AsyncSession, grievance_id: str, citizen_id: str, answers: dict) -> Grievance:
    """The citizen adds the details the active local rules ask for. Only their own open case; only asked fields."""
    g = await db.get(Grievance, grievance_id)
    if g is None or str(g.citizen_id) != citizen_id:
        raise ServiceError(404, "Complaint not found")
    if g.status in ("RESOLVED", "CLOSED"):
        raise ServiceError(409, "This complaint is already finished")
    snap = await policy_updates.active(db)
    eff = policy_updates.ps.effective(snap, g.category_id, g.taluka)
    asked = set(eff.required_fields if eff else [])
    extra = set(answers) - asked
    if extra:
        raise ServiceError(422, f"Not asked for this complaint: {', '.join(sorted(extra))[:200]}")
    async with UnitOfWork(db) as uow:
        g.answers = {**(g.answers or {}), **answers}
        g.missing_fields, g.invalid_fields = policy_updates.ps.check_answers(snap, eff.required_fields, g.answers)
        g.version += 1
        await uow.audit(actor_type="CITIZEN", actor_id=citizen_id, action="DETAILS_ADDED", record_type="grievance",
                        record_id=g.grievance_id, policy_version=snap.version,
                        summary=f"Citizen answered {', '.join(sorted(answers))}; still needed: "
                                f"{', '.join(g.missing_fields + g.invalid_fields) or 'nothing'}")
    return g


async def citizen_feedback(db: AsyncSession, grievance_id: str, citizen_id: str | None, fixed: bool,
                           comment: str | None) -> Grievance:
    actor = sm.Actor(role="CITIZEN", id=citizen_id)
    if fixed:
        result = await sm.transition(db, grievance_id, sm.Status.CLOSED, actor,
                                     reason="Citizen confirmed the problem is fixed",
                                     updates={"citizen_confirmed_resolution": True})
        await _shorten_tracking_links(db, grievance_id)
        return result.grievance
    return await dispute(db, grievance_id, citizen_id, comment or "Citizen says the problem is not fixed")


async def dispute(db: AsyncSession, grievance_id: str, citizen_id: str | None, reason: str) -> Grievance:
    result = await sm.transition(
        db, grievance_id, sm.Status.REOPENED, sm.Actor(role="CITIZEN", id=citizen_id),
        reason=f"Dispute: {reason[:300]}",
        updates={"citizen_confirmed_resolution": False},
    )
    # Extension 07: the same complaint is reopened AND moves up one level (supervisor, then senior officer) with a
    # new deadline; one escalation per dispute (the key carries the version the dispute was made on)
    g = result.grievance
    await escalation.escalate(db, grievance_id, trigger="DISPUTE", trigger_key=f"dispute:v{g.version}",
                              reason="citizen dispute: problem not fixed")
    await db.refresh(g)
    return g


async def _shorten_tracking_links(db: AsyncSession, grievance_id: str) -> None:
    days = get_settings().tracking_link_days_after_close
    async with UnitOfWork(db):
        for link in (await db.scalars(select(TrackingLink).where(TrackingLink.grievance_id == grievance_id))).all():
            link.expires_at = min(link.expires_at, utc_now() + timedelta(days=days))


async def citizen_grievances(db: AsyncSession, citizen_id: str) -> list[Grievance]:
    return list((await db.scalars(select(Grievance).where(Grievance.citizen_id == uuid.UUID(citizen_id))
                                  .order_by(Grievance.created_at.desc()).limit(50))).all())


# ---------------- staff side ----------------
def staff_actor(user: dict) -> sm.Actor:
    return sm.Actor(role=user["role"], id=user["sub"], department_id=user.get("dept"))


def _prefilter(query, actor: sm.Actor):
    """Narrow the SQL query to what the role could possibly see; OPA then decides per ticket."""
    if actor.role == "OFFICER":
        return query.where(Grievance.department_id == actor.department_id, Grievance.sensitive.is_(False))
    if actor.role == "SENSITIVE_OFFICER":
        return query.where(Grievance.sensitive.is_(True))
    return query  # SUPERVISOR, ADMIN: OPA reduces what they see per ticket


async def staff_view(db: AsyncSession, g: Grievance, actor: sm.Actor) -> dict | None:
    decision = await policy.view_level(actor.as_opa(), sm.ticket_for_opa(g))
    level = decision.outcome
    if level == "NONE":
        return None
    category = await db.get(Category, g.category_id)
    view = {
        "grievance_id": g.grievance_id, "status": g.status, "priority": g.priority, "category_id": g.category_id,
        "category": category.category if category else None, "department_id": g.department_id,
        "sla_due_at": g.sla_due_at, "escalation_level": g.escalation_level, "sensitive": g.sensitive,
        "version": g.version, "view_level": level, "access_rules": decision.reasons,
        "parent_grievance_id": g.parent_grievance_id,
        "linked_ticket_ids": [x.grievance_id for x in await linked_tickets(db, g)],
    }
    if level == "TICKET_ONLY":
        return view
    citizen = await db.get(Citizen, g.citizen_id) if g.citizen_id else None
    name = encryption.decrypt(citizen.name_enc) if citizen else None
    # Extension 02: phone / Aadhaar / e-mail / PAN typed inside the text are masked on every screen; the name too
    # unless the officer may see the full case
    text_out = identity_masking.mask_text(g.complaint_text, [] if level == "FULL" else [name or ""])
    view.update({
        "subcategory": category.subcategory if category else None, "complaint_text": text_out,
        "summary": g.summary, "language": g.language, "channel": g.channel, "taluka": g.taluka,
        "locality": g.locality, "sentiment": g.sentiment, "confidence": float(g.confidence) if g.confidence else None,
        "priority_score": float(g.priority_score) if g.priority_score is not None else None,
        "danger_words": g.danger_words, "route_decision": g.route_decision, "route_reasons": g.route_reasons,
        "policy_version": g.policy_version, "assigned_to": str(g.assigned_to) if g.assigned_to else None,
        "created_at": g.created_at, "ai_label": "AI-generated, please check" if g.summary else None,
        # agent advice (evidence only; OPA decided the route)
        "similar_cases": g.similar_cases, "duplicate_candidates": g.duplicate_candidates,
        "rag_agreement": float(g.rag_agreement) if g.rag_agreement is not None else None,
        "keyword_fit": float(g.keyword_fit) if g.keyword_fit is not None else None,
        "llm_confidence": float(g.llm_confidence) if g.llm_confidence is not None else None,
        "delay_risk": float(g.delay_risk) if g.delay_risk is not None else None,
        "delay_risk_basis": g.delay_risk_basis, "recurrence": g.recurrence, "trace_id": g.trace_id,
        "injection_flags": list(g.injection_flags or []),
    })
    if level == "FULL" and citizen:
        view["complainant"] = {"name": name, "mobile": encryption.mask_mobile(encryption.decrypt(citizen.mobile_enc))}
    else:
        view["complainant"] = {"name": identity_masking.mask_name(name) if name else None, "mobile": "hidden"}
    return view


async def list_for_staff(db: AsyncSession, actor: sm.Actor, *, status: str | None, limit: int, offset: int
                         ) -> list[dict]:
    query = _prefilter(select(Grievance), actor)
    if status:
        query = query.where(Grievance.status == status)
    rows = (await db.scalars(query.order_by(Grievance.sla_due_at.asc().nulls_last()).limit(limit).offset(offset))).all()
    views = [await staff_view(db, g, actor) for g in rows]
    return [v for v in views if v is not None]


async def assign(db: AsyncSession, grievance_id: str, staff_id: str, actor: sm.Actor, expected_version: int | None
                 ) -> Grievance:
    assignee = await db.get(StaffUser, uuid.UUID(staff_id))
    g = await db.get(Grievance, grievance_id)
    if g is None:
        raise sm.NotFound(grievance_id)
    if assignee is None or not assignee.is_active or assignee.role not in ("OFFICER", "SENSITIVE_OFFICER"):
        raise ServiceError(422, "Assignee must be an active officer")
    if g.sensitive and assignee.role != "SENSITIVE_OFFICER":
        raise ServiceError(422, "Sensitive cases can only be assigned to the sensitive-case officer")
    if not g.sensitive and assignee.department_id != g.department_id:
        raise ServiceError(422, "Assignee must belong to the ticket's department")
    result = await sm.transition(db, grievance_id, sm.Status.ASSIGNED, actor,
                                 reason=f"Assigned to {assignee.display_name}",
                                 expected_version=expected_version, updates={"assigned_to": assignee.id})
    return result.grievance
