"""Extension 05: silent citizens. Silence never counts as agreement that a problem is fixed.

Two things wait for the citizen:
  CONFIRM  the officer marked the case RESOLVED and the citizen has not said "fixed" or "not fixed"
  DETAILS  the active local rules still need answers (missing / invalid intake fields)

scan() (runs with the SLA check, also on the demo clock):
  - every REMIND_EVERY_H hours of silence a reminder e-mail is sent, at most MAX_REMINDERS times per wait
    (one row per reminder in citizen_reminders, unique, so running the job again never sends twice)
  - after the last reminder, an URGENT case (high / critical priority, sensitive, vulnerable people or danger words)
    raises a CITIZEN_SILENT alert so a person follows it up (phone call, visit). Ordinary cases simply keep waiting.
  - no status is ever changed here: a RESOLVED case stays RESOLVED (not CLOSED) until the citizen answers.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.clock import business_now
from app.core.unit_of_work import UnitOfWork
from app.database.models import Alert, CitizenReminder, Grievance, GrievanceStatusHistory
from app.security import encryption

log = logging.getLogger(__name__)
REMIND_EVERY_H = 48
MAX_REMINDERS = 2
OPEN = ("ROUTED", "HUMAN_REVIEW", "ASSIGNED", "IN_PROGRESS", "REOPENED")
URGENT_PRIORITIES = ("HIGH", "CRITICAL")


@dataclass
class FollowUp:
    reminders: int = 0
    flagged: int = 0


def urgent(g: Grievance) -> bool:
    return (g.priority in URGENT_PRIORITIES or bool(g.sensitive) or bool(g.vulnerability)
            or bool(g.danger_words))


def plan(base: datetime, now: datetime, sent: int) -> str | None:
    """Pure rule (unit-tested): "remind", "flag" or None for a wait that started at `base` with `sent` reminders."""
    waited = now - base
    if sent < MAX_REMINDERS and waited >= timedelta(hours=REMIND_EVERY_H * (sent + 1)):
        return "remind"
    if sent >= MAX_REMINDERS and waited >= timedelta(hours=REMIND_EVERY_H * (MAX_REMINDERS + 1)):
        return "flag"
    return None


async def _waits(db: AsyncSession) -> list[tuple[str, str, datetime]]:
    """(grievance_id, kind, since) for every case where the system is waiting for the citizen."""
    resolved_at = (select(GrievanceStatusHistory.grievance_id, func.max(GrievanceStatusHistory.created_at).label("at"))
                   .where(GrievanceStatusHistory.to_status == "RESOLVED")
                   .group_by(GrievanceStatusHistory.grievance_id).subquery())
    confirm = (await db.execute(select(Grievance.grievance_id, resolved_at.c.at)
                                .join(resolved_at, resolved_at.c.grievance_id == Grievance.grievance_id)
                                .where(Grievance.status == "RESOLVED", Grievance.citizen_id.is_not(None)))).all()
    details = (await db.execute(select(Grievance.grievance_id, Grievance.created_at).where(
        Grievance.status.in_(OPEN), Grievance.citizen_id.is_not(None),
        func.jsonb_array_length(Grievance.missing_fields) + func.jsonb_array_length(Grievance.invalid_fields) > 0,
    ))).all()
    return [(gid, "CONFIRM", at) for gid, at in confirm] + [(gid, "DETAILS", at) for gid, at in details]


async def _act(db: AsyncSession, gid: str, kind: str, since: datetime, now: datetime) -> str | None:
    wait_key = f"{kind}:{since:%Y%m%d%H%M%S}"
    async with UnitOfWork(db) as uow:
        g = await db.scalar(select(Grievance).where(Grievance.grievance_id == gid).with_for_update())
        if g is None:
            return None
        sent = await db.scalar(select(func.count()).select_from(CitizenReminder).where(
            CitizenReminder.grievance_id == gid, CitizenReminder.reminder_key.like(f"{wait_key}:%"))) or 0
        step = plan(since, now, sent)
        if step == "remind":
            number = sent + 1
            db.add(CitizenReminder(grievance_id=gid, kind=kind, reminder_key=f"{wait_key}:{number}", number=number,
                                   sent_at=now))
            values = {"gid": gid, "n": number, "link": f"{get_settings().public_base_url.rstrip('/')}/citizen"}
            uow.outbox("notify.citizen", gid, {
                "citizen_id": str(g.citizen_id), "language": g.language, "includes_details": False,
                "template": "reminder_confirm" if kind == "CONFIRM" else "reminder_details",
                "values_enc": encryption.encrypt(json.dumps(values))},
                idempotency_key=f"{gid}:reminder:{wait_key}:{number}")
            await uow.audit(actor_type="SYSTEM", actor_id="follow-up", action="CITIZEN_REMINDED",
                            record_type="grievance", record_id=gid,
                            summary=f"Reminder {number} of {MAX_REMINDERS} sent: "
                                    + ("is the problem really fixed?" if kind == "CONFIRM" else "details still needed")
                                    + ". The case stays open; silence is not taken as agreement.")
            return "remind"
        if step == "flag" and urgent(g):
            text = (f"{gid}: urgent case, the citizen has not replied after {MAX_REMINDERS} reminders "
                    + ("(is it fixed?)" if kind == "CONFIRM" else "(details needed)")
                    + ". Please follow up by phone or a visit. The case stays open." if not g.sensitive else
                    f"Sensitive ticket {gid}: no reply from the citizen after reminders. Follow up in the "
                    f"restricted queue.")
            added = await db.execute(insert(Alert).values(
                grievance_id=gid, kind="CITIZEN_SILENT", level=0 if kind == "CONFIRM" else 1,
                audience="SENSITIVE_OFFICER" if g.sensitive else "DEPARTMENT", department_id=g.department_id,
                message=text, district_id=g.district_id).on_conflict_do_nothing(constraint="uq_alert_once"))
            if added.rowcount:
                await uow.audit(actor_type="SYSTEM", actor_id="follow-up", action="SILENT_CITIZEN_FLAGGED",
                                record_type="grievance", record_id=gid,
                                summary=f"No reply after {MAX_REMINDERS} reminders on an urgent case: flagged for "
                                        "human follow-up. Status unchanged.")
                return "flag"
    return None


async def scan(db: AsyncSession, now: datetime | None = None) -> FollowUp:
    now = now or await business_now(db)
    waits = await _waits(db)
    await db.rollback()
    out = FollowUp()
    for gid, kind, since in waits:
        try:
            step = await _act(db, gid, kind, since, now)
        except Exception:  # noqa: BLE001 - one bad case must not stop the others
            log.exception("follow-up failed for %s", gid)
            await db.rollback()
            continue
        out.reminders += step == "remind"
        out.flagged += step == "flag"
    return out
