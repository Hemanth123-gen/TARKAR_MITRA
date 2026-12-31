"""SLA checker (plan section 7): runs every 10 minutes under a Postgres advisory lock (one copy only).

    warning    : 75% of the SLA time used, OR the delay-risk model predicts it will be late (risk >= 0.70)
                 once half the time is used
    escalation : at the deadline -> escalation_level + 1 (a flag, not a status), audit row, webhook event
                 "grievance.escalated"; one more level for every further full SLA period that passes
    audience   : the responsible department; SENSITIVE tickets alert ONLY the sensitive-case officer and the
                 message carries no complaint details (N-SENSITIVE-NO-DETAILS)

Business time comes from the demo clock (core.clock.business_now) so alerts can be shown on cue.
Each alert is written once (unique ticket + kind + level), so re-runs never send duplicates.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_now
from app.core.unit_of_work import UnitOfWork
from app.database.models import Alert, Category, Grievance
from app.escalation import service as escalation
from app.followup import service as followup

# escalation chain: 1 = department head, 2 = district office, 3 = Collector (never beyond)
MAX_ESCALATION = 3

log = logging.getLogger(__name__)
OPEN = ("SUBMITTED", "ROUTED", "HUMAN_REVIEW", "ASSIGNED", "IN_PROGRESS", "REOPENED")
WARN_AT = 0.75
RISK_WARN = 0.70
RISK_MIN_ELAPSED = 0.50
BATCH = 200


@dataclass
class ScanResult:
    scanned: int = 0
    warnings: int = 0
    escalations: int = 0
    reminders: int = 0   # Extension 05: reminder e-mails to silent citizens
    silent_flagged: int = 0


def classify(now: datetime, due: datetime, sla_days: int, delay_risk: float | None) -> tuple[str | None, int]:
    """Pure rule (unit-tested): returns (kind, periods_overdue). kind is None, SLA_WARNING or SLA_BREACH."""
    total = timedelta(days=max(sla_days, 1))
    start = due - total
    elapsed = (now - start) / total
    if now >= due:
        return "SLA_BREACH", 1 + int((now - due) / total)
    if elapsed >= WARN_AT or (delay_risk is not None and delay_risk >= RISK_WARN and elapsed >= RISK_MIN_ELAPSED):
        return "SLA_WARNING", 0
    return None, 0


def _message(g: Grievance, kind: str, due: datetime, level: int) -> str:
    when = due.strftime("%d %b %Y %H:%M UTC")
    if g.sensitive:  # no complaint details for sensitive cases
        return f"Sensitive ticket {g.grievance_id}: {'deadline passed' if kind == 'SLA_BREACH' else 'deadline near'}" \
               f" ({when}). Open it in the restricted queue."
    if kind == "SLA_BREACH":
        return f"{g.grievance_id} missed its deadline ({when}); escalated to level {level}. Priority {g.priority}."
    return f"{g.grievance_id} is close to its deadline ({when}). Priority {g.priority}, status {g.status}."


async def scan(db: AsyncSession) -> ScanResult:
    now = await business_now(db)
    rows = (await db.execute(
        select(Grievance.grievance_id, Grievance.sla_due_at, Grievance.delay_risk, Category.sla_days,
               Grievance.escalation_level)
        .join(Category, Category.category_id == Grievance.category_id)
        .where(Grievance.status.in_(OPEN), Grievance.sla_due_at.is_not(None),
               Grievance.sla_due_at <= now + timedelta(days=30))  # indexed; far-future tickets cannot alert yet
    )).all()
    result = ScanResult(scanned=len(rows))
    due_now = []
    for gid, due, risk, sla_days, esc in rows:
        kind, periods = classify(now, due, sla_days, float(risk) if risk is not None else None)
        if kind is not None:
            due_now.append((gid, due, kind, periods, 1 if kind == "SLA_BREACH" else esc))
    # one query: which of these alerts exist already? (re-runs then cost one SELECT, not one lock per ticket)
    if due_now:
        sent = set((await db.execute(select(Alert.grievance_id, Alert.kind, Alert.level).where(
            Alert.grievance_id.in_([d[0] for d in due_now])))).all())
        due_now = [d[:4] for d in due_now if (d[0], d[2], d[4]) not in sent]
        await db.rollback()  # end the read transaction before the write batches
    # batches of BATCH tickets per transaction (one commit, not one per ticket); a SAVEPOINT per ticket so one
    # bad ticket is skipped without spoiling the rest of its batch
    for start in range(0, len(due_now), BATCH):
        async with UnitOfWork(db):
            for gid, due, kind, periods in due_now[start:start + BATCH]:
                try:
                    async with db.begin_nested():
                        applied = await _apply(db, gid, kind, periods, due)
                except Exception:  # noqa: BLE001 - one bad ticket must not stop the whole scan
                    log.exception("SLA check failed for %s", gid)
                    continue
                if applied and kind == "SLA_BREACH":
                    result.escalations += 1
                elif applied:
                    result.warnings += 1
    result.escalations += await escalation.scan_levels(db, now)  # missed supervisor / senior officer deadlines
    follow = await followup.scan(db, now)  # Extension 05: silent citizens (reminders; urgent ones to a person)
    result.reminders, result.silent_flagged = follow.reminders, follow.flagged
    return result


async def _apply(db: AsyncSession, gid: str, kind: str, periods: int, due: datetime) -> bool:
    """Write the alert (once) and, for a breach, raise the escalation level. One transaction."""
    async with UnitOfWork(db) as uow:
        g = await db.scalar(select(Grievance).where(Grievance.grievance_id == gid).with_for_update()
                            .execution_options(populate_existing=True))
        if g is None or g.status not in OPEN:
            return False
        # Extension 07: one breach alert for the department; the climb (supervisor -> senior officer -> human
        # intervention) runs on each level's own deadline in escalation.service
        level = 1 if kind == "SLA_BREACH" else g.escalation_level
        inserted = await db.execute(
            insert(Alert).values(grievance_id=gid, kind=kind, level=level,
                                 audience="SENSITIVE_OFFICER" if g.sensitive else "DEPARTMENT",
                                 department_id=g.department_id, message=_message(g, kind, due, level),
                                 district_id=g.district_id)
            .on_conflict_do_nothing(constraint="uq_alert_once").returning(Alert.id))
        if inserted.scalar() is None:
            return False  # already alerted for this level
        if kind == "SLA_BREACH" and g.escalation_level == 0:
            await escalation.escalate(db, gid, trigger="DEADLINE", trigger_key="deadline:L0",
                                      reason="the duty officer's deadline passed")
        else:
            await uow.audit(actor_type="SYSTEM", actor_id="sla-checker", action=f"ALERT_{kind}",
                            record_type="grievance", record_id=gid,
                            summary=f"{kind.replace('_', ' ').title()} alert raised for the "
                                    f"{'sensitive-case officer' if g.sensitive else 'department'}")
    return True
