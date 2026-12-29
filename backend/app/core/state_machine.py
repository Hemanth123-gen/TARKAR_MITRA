"""Every status change goes through here. OPA decides; the Core records.

Steps (one transaction):
  1. lock the ticket row (SELECT ... FOR UPDATE) and check its version (no lost updates)
  2. ask OPA (takrar.transition); 3. second, independent sensitive-case lock in code
  4. update the ticket + status history + audit row + outbox event, then commit
If OPA denies, nothing changes and the denial itself is audited.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.policy import service as policy
from app.config import get_settings
from app.core.clock import utc_now
from app.core.unit_of_work import UnitOfWork
from app.database.models import Category, Grievance
from app.security import encryption


class Status(StrEnum):
    SUBMITTED = "SUBMITTED"
    ROUTED = "ROUTED"
    HUMAN_REVIEW = "HUMAN_REVIEW"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"
    REOPENED = "REOPENED"


# The citizen gets an e-mail when the work moves (not for the quick automatic steps right after filing).
EMAIL_STATUS = {"ASSIGNED": {"en": "assigned to an officer", "hi": "अधिकारी को सौंपी गई", "mr": "अधिकाऱ्याकडे सोपवली"},
                "IN_PROGRESS": {"en": "in progress", "hi": "प्रगति पर है", "mr": "प्रगतीपथावर आहे"},
                "RESOLVED": {"en": "resolved - please confirm", "hi": "हल - कृपया पुष्टि करें",
                             "mr": "सोडवली - कृपया खात्री करा"},
                "CLOSED": {"en": "closed", "hi": "बंद", "mr": "बंद"},
                "REOPENED": {"en": "reopened", "hi": "फिर से खोली गई", "mr": "पुन्हा उघडली"}}

# Webhooks the brief asks for: route, resolve, escalate (+ reopen and close for completeness).
EVENT_FOR_STATUS = {
    Status.ROUTED: "grievance.routed", Status.HUMAN_REVIEW: "grievance.human_review",
    Status.ASSIGNED: "grievance.assigned", Status.RESOLVED: "grievance.resolved",
    Status.CLOSED: "grievance.closed", Status.REOPENED: "grievance.reopened",
}


@dataclass(frozen=True)
class Actor:
    role: str  # AI_SYSTEM | OFFICER | SENSITIVE_OFFICER | SUPERVISOR | ADMIN | CITIZEN
    id: str | None = None
    department_id: str | None = None

    @property
    def audit_type(self) -> str:
        return {"AI_SYSTEM": "AI_SYSTEM", "CITIZEN": "CITIZEN"}.get(self.role, "HUMAN")

    def as_opa(self) -> dict:
        return {"role": self.role, "department_id": self.department_id}


@dataclass
class AiContext:
    """Extra audit detail when the actor is an AI agent."""
    agent: str
    model: str | None = None
    confidence: float | None = None
    trace_id: str | None = None


class TransitionDenied(Exception):
    def __init__(self, reasons: list[str]):
        super().__init__(", ".join(reasons))
        self.reasons = reasons


class VersionConflict(Exception):
    pass


class NotFound(Exception):
    pass


@dataclass
class TransitionResult:
    grievance: Grievance
    from_status: str
    rule_ids: list[str] = field(default_factory=list)


def ticket_for_opa(g: Grievance) -> dict:
    return {"status": g.status, "category_id": g.category_id, "department_id": g.department_id,
            "sensitive": g.sensitive, "identity_hiding": g.identity_hiding,
            "citizen_confirmed_resolution": g.citizen_confirmed_resolution}


async def transition(
    db: AsyncSession, grievance_id: str, to_status: Status, actor: Actor, *, reason: str,
    expected_version: int | None = None, updates: dict | None = None, ai: AiContext | None = None,
    extra_events: list[tuple[str, dict]] | None = None,
) -> TransitionResult:
    denied: list[str] | None = None
    async with UnitOfWork(db) as uow:
        # populate_existing: always use the freshly locked row, never an older copy cached in this session
        g = await db.scalar(select(Grievance).where(Grievance.grievance_id == grievance_id)
                            .with_for_update().execution_options(populate_existing=True))
        if g is None:
            raise NotFound(grievance_id)
        if expected_version is not None and g.version != expected_version:
            raise VersionConflict(f"ticket changed (now version {g.version}); reload and try again")
        # An update value may be a function of the locked row, e.g. escalation_level + 1.
        updates = {k: (v(g) if callable(v) else v) for k, v in (updates or {}).items()}
        if updates.get("citizen_confirmed_resolution") is True and actor.role != "CITIZEN":
            raise TransitionDenied(["CORE-ONLY-CITIZEN-CONFIRMS"])  # nobody can say "fixed" for the citizen
        ticket = ticket_for_opa(g)
        ticket.update({k: v for k, v in updates.items() if k == "citizen_confirmed_resolution"})

        decision = await policy.can_transition(actor.as_opa(), ticket, str(to_status))
        reasons = list(decision.reasons)
        # Lock 2 of 3 (lock 1 = OPA, lock 3 = API 403): independent code check, even if OPA had a bug.
        if actor.role == "AI_SYSTEM" and to_status in (Status.RESOLVED, Status.CLOSED):
            category = await db.get(Category, g.category_id)
            if g.sensitive or (category is not None and category.sensitive):
                reasons.append("CORE-AI-NEVER-CLOSE-SENSITIVE")
                decision = policy.PolicyDecision(outcome=False, reasons=reasons,
                                                 policy_version=decision.policy_version)
        if decision.outcome is not True:
            denied = reasons or ["DENIED"]
        else:
            from_status = g.status
            for key, value in updates.items():
                setattr(g, key, value)
            g.status, g.version, g.updated_at = str(to_status), g.version + 1, utc_now()
            uow.status_history(g.grievance_id, from_status, str(to_status), actor_type=actor.audit_type,
                               actor_id=actor.id, reason=reason, rule_ids=reasons)
            await uow.audit(
                actor_type=actor.audit_type, actor_id=actor.id, action=f"STATUS_{from_status}_TO_{to_status}",
                record_type="grievance", record_id=g.grievance_id, rule_ids=reasons,
                policy_version=decision.policy_version, summary=reason,
                agent=ai.agent if ai else None, model=ai.model if ai else None,
                confidence=ai.confidence if ai else None, trace_id=ai.trace_id if ai else None,
            )
            event = EVENT_FOR_STATUS.get(to_status)
            payload = {"grievance_id": g.grievance_id, "from": from_status, "to": str(to_status),
                       "department_id": g.department_id, "version": g.version}
            if event:
                uow.outbox(event, g.grievance_id, payload, idempotency_key=f"{g.grievance_id}:v{g.version}:{event}")
            label = EMAIL_STATUS.get(str(to_status))
            if label and g.citizen_id:  # status e-mail (no complaint details: safe for sensitive cases too)
                values = {"gid": g.grievance_id, "status": label.get(g.language, label["en"]),
                          "link": f"{get_settings().public_base_url.rstrip('/')}/citizen"}
                uow.outbox("notify.citizen", g.grievance_id, {
                    "citizen_id": str(g.citizen_id), "template": "status", "language": g.language,
                    "values_enc": encryption.encrypt(json.dumps(values)), "includes_details": False,
                }, idempotency_key=f"{g.grievance_id}:v{g.version}:status-mail")
            for extra_type, extra_payload in extra_events or []:
                uow.outbox(extra_type, g.grievance_id, {**payload, **extra_payload},
                           idempotency_key=f"{g.grievance_id}:v{g.version}:{extra_type}")
            return TransitionResult(g, from_status, reasons)

    # Denied: nothing changed above. Record the attempt in its own small transaction.
    async with UnitOfWork(db) as uow:
        await uow.audit(
            actor_type=actor.audit_type, actor_id=actor.id, action=f"STATUS_CHANGE_DENIED_TO_{to_status}",
            record_type="grievance", record_id=grievance_id, rule_ids=denied,
            summary=f"Refused by policy: {', '.join(denied)}",
            agent=ai.agent if ai else None, model=ai.model if ai else None,
            confidence=ai.confidence if ai else None, trace_id=ai.trace_id if ai else None,
        )
    raise TransitionDenied(denied)
