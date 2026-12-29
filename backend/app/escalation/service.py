"""Extension 07: reopening and escalating missed deadlines.

Levels: 0 duty officer (the department) -> 1 supervisor -> 2 senior officer -> missed again: human intervention.
Triggers: a citizen dispute (the same complaint is reopened) or a missed deadline at the current level.

escalate() moves the case up exactly one level per trigger:
  - the new owner (the supervisor / senior officer account) is notified (alert + webhook event) and a NEW
    deadline starts: now + the category's escalation hours for that level (policy V4: e.g. 12|6; before: 24|12)
  - the original age (created_at), the original deadline (sla_due_at), evidence and every earlier deadline are kept;
    each step is one escalation_events row with the previous and the new deadline and the reason
  - a trigger is processed once (unique (case, trigger_key)); running the checker again changes nothing
  - at the top level a missed deadline sets needs_human (flag for human intervention); it never closes anything
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_now
from app.core.unit_of_work import UnitOfWork
from app.database.models import Alert, EscalationEvent, Grievance, StaffUser

log = logging.getLogger(__name__)
OPEN = ("ROUTED", "HUMAN_REVIEW", "ASSIGNED", "IN_PROGRESS", "REOPENED", "SUBMITTED")
LEVEL_OWNER = {1: "supervisor", 2: "senior.officer"}   # the demo accounts that hold level 1 / level 2
LEVEL_NAME = {0: "duty officer", 1: "supervisor", 2: "senior officer"}
TOP = 2
DEFAULT_HOURS = (24, 12)


async def _owner(db: AsyncSession, level: int) -> StaffUser | None:
    username = LEVEL_OWNER.get(level)
    return await db.scalar(select(StaffUser).where(StaffUser.username == username,
                                                   StaffUser.is_active.is_(True))) if username else None


async def escalate(db: AsyncSession, gid: str, *, trigger: str, trigger_key: str, reason: str,
                   now: datetime | None = None) -> bool:
    """Move one case up one level for one trigger. False if this trigger was already processed (or case closed)."""
    now = now or await business_now(db)
    async with UnitOfWork(db) as uow:
        g = await db.scalar(select(Grievance).where(Grievance.grievance_id == gid).with_for_update()
                            .execution_options(populate_existing=True))
        if g is None or g.status not in OPEN:
            return False
        done = await db.scalar(select(EscalationEvent.id).where(EscalationEvent.grievance_id == gid,
                                                                EscalationEvent.trigger_key == trigger_key))
        if done:
            return False
        hours = list(g.escalation_hours or DEFAULT_HOURS)
        previous = g.level_due_at or g.sla_due_at
        from_level = g.escalation_level
        if from_level >= TOP:  # the senior officer missed it too: a person must step in now
            if g.needs_human:
                return False
            g.needs_human = True
            to_level, owner, new_due, human = TOP, g.escalated_to, None, True
            kind, text = "HUMAN_INTERVENTION", (
                f"{gid}: the senior officer's deadline passed too. Human intervention needed now."
                if not g.sensitive else f"Sensitive ticket {gid}: top-level deadline passed. Human intervention.")
        else:
            to_level = from_level + 1
            owner_user = await _owner(db, to_level)
            owner = owner_user.id if owner_user else None
            new_due = now + timedelta(hours=hours[to_level - 1])
            g.escalation_level, g.escalated_to, g.level_due_at, human = to_level, owner, new_due, False
            kind, text = "ESCALATED", (
                f"{gid} escalated to the {LEVEL_NAME[to_level]} ({reason}). New deadline "
                f"{new_due.strftime('%d %b %Y %H:%M UTC')}." if not g.sensitive else
                f"Sensitive ticket {gid} escalated to level {to_level}. Open it in the restricted queue.")
        g.version += 1
        db.add(EscalationEvent(grievance_id=gid, trigger_key=trigger_key, trigger=trigger, from_level=from_level,
                               to_level=to_level, owner_id=owner, previous_due=previous, new_due=new_due,
                               human_intervention=human, reason=reason, at=now))
        await db.execute(insert(Alert).values(
            grievance_id=gid, kind=kind, level=to_level + (1 if human else 0),
            audience="SENSITIVE_OFFICER" if g.sensitive else "LEADS", department_id=g.department_id,
            message=text, district_id=g.district_id).on_conflict_do_nothing(constraint="uq_alert_once"))
        uow.outbox("grievance.escalated", gid, {
            "grievance_id": gid, "category_id": g.category_id, "department_id": g.department_id,
            "priority": g.priority, "escalation_level": to_level, "reason": reason, "sensitive": g.sensitive,
            "human_intervention": human, "new_deadline": new_due.isoformat() if new_due else None},
            idempotency_key=f"{gid}:escalation:{trigger_key}")
        step = ", human intervention flagged" if human else f", new deadline {new_due:%d %b %H:%M}"
        kept = f". Earlier deadline kept: {previous:%d %b %H:%M}" if previous else ""
        await uow.audit(actor_type="SYSTEM", actor_id="escalation",
                        action="HUMAN_INTERVENTION_FLAGGED" if human else "ESCALATED", record_type="grievance",
                        record_id=gid, summary=f"{trigger.title()}: level {from_level} -> {to_level} "
                                               f"({LEVEL_NAME[to_level]}){step}. Reason: {reason}{kept}")
    return True


async def scan_levels(db: AsyncSession, now: datetime | None = None) -> int:
    """Missed deadline at the supervisor / senior officer level -> one level up (or human intervention)."""
    now = now or await business_now(db)
    rows = (await db.execute(select(Grievance.grievance_id, Grievance.escalation_level).where(
        Grievance.status.in_(OPEN), Grievance.level_due_at.is_not(None), Grievance.level_due_at <= now,
        Grievance.needs_human.is_(False)))).all()
    await db.rollback()
    moved = 0
    for gid, level in rows:
        try:
            if await escalate(db, gid, trigger="DEADLINE", trigger_key=f"deadline:L{level}",
                              reason=f"the {LEVEL_NAME[level]}'s deadline passed", now=now):
                moved += 1
        except Exception:  # noqa: BLE001 - one bad case must not stop the scan
            log.exception("escalation failed for %s", gid)
            await db.rollback()
    return moved
