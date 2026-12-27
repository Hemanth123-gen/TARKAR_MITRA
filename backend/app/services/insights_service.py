"""Bottleneck insights for the supervisor (official requirement) and the staff hotspot map. Counts only, no AI.

bottlenecks()  where open tickets are stuck: per department, per stage, per taluka, plus repeated problems and the
               late share of the 800 history cases. Each stuck department gets ONE main cause, chosen by plain rules
               (main_cause), so a judge can check every number.
hotspots()     open tickets per taluka with a map position (the taluka town, not the citizen's address).

Sensitive tickets are never counted per department, taluka or category (a small count could point to a person);
the supervisor only gets their overall number, the same as the TICKET_ONLY access rule allows.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Integer, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.clock import business_now
from app.core.talukas import CENTRES
from app.database.models import (
    Category,
    Department,
    Grievance,
    GrievanceHistory,
    GrievanceStatusHistory,
    StaffUser,
)
from app.services.sla_service import OPEN, WARN_AT

WAITING_FOR_OFFICER = ("SUBMITTED", "ROUTED", "REOPENED")
CAUSE_TEXT = {
    "NO_OFFICER": "No active officer in this department, so tickets wait in the queue",
    "WAITING_FOR_OFFICER": "Most tickets are waiting to be given to an officer",
    "WAITING_FOR_REVIEW": "Most tickets are waiting for a human review",
    "NOT_STARTED": "Most tickets are assigned but the work has not started",
    "WORK_IS_SLOW": "Work has started on most tickets but is not finished",
    "MIXED": "Tickets are delayed at different stages",
}


@dataclass(frozen=True)
class OpenTicket:
    department_id: str | None
    taluka: str | None
    status: str
    due: datetime | None
    sla_days: int
    since: datetime          # when the ticket entered its current status
    escalation_level: int = 0
    sensitive: bool = False


def deadline_state(now: datetime, due: datetime | None, sla_days: int) -> str:
    """'late' | 'near' (75% of the time used, same rule as the SLA checker) | 'ok'."""
    if due is None:
        return "ok"
    if now >= due:
        return "late"
    return "near" if now >= due - (1 - WARN_AT) * timedelta(days=max(sla_days, 1)) else "ok"


def main_cause(stages: Counter, has_officer: bool, late: int, near: int) -> str | None:
    """The one reason shown to the supervisor. None = this department has no bottleneck."""
    total = sum(stages.values())
    waiting = sum(stages[s] for s in WAITING_FOR_OFFICER)
    if not has_officer and total:
        return "NO_OFFICER"
    if not (late or near):
        return None
    for cause, count in (("WAITING_FOR_REVIEW", stages["HUMAN_REVIEW"]), ("WAITING_FOR_OFFICER", waiting),
                         ("NOT_STARTED", stages["ASSIGNED"]), ("WORK_IS_SLOW", stages["IN_PROGRESS"])):
        if count * 2 > total:
            return cause
    return "MIXED"


def summarise(tickets: list[OpenTicket], now: datetime, departments: dict[str, str], staffed: set[str]) -> dict:
    """Pure calculation (unit-tested): open tickets -> summary, departments, stages, talukas."""
    by_dept, by_taluka, by_stage = defaultdict(list), defaultdict(list), defaultdict(list)
    normal = [t for t in tickets if not t.sensitive]
    for t in normal:
        by_dept[t.department_id].append(t)
        by_stage[t.status].append(t)
        if t.taluka:
            by_taluka[t.taluka].append(t)

    def counts(rows: list[OpenTicket]) -> dict:
        state = Counter(deadline_state(now, t.due, t.sla_days) for t in rows)
        return {"open": len(rows), "late": state["late"], "near_deadline": state["near"]}

    def waiting_hours(rows: list[OpenTicket]) -> float:
        return round(sum(max((now - t.since).total_seconds(), 0) for t in rows) / 3600 / len(rows), 1)

    depts = []
    for dept_id, rows in by_dept.items():
        c, stages = counts(rows), Counter(t.status for t in rows)
        cause = main_cause(stages, dept_id in staffed, c["late"], c["near_deadline"])
        depts.append({"department_id": dept_id, "department": departments.get(dept_id), **c,
                      "escalated": sum(t.escalation_level > 0 for t in rows), "has_officer": dept_id in staffed,
                      "stages": dict(stages), "average_wait_hours": waiting_hours(rows),
                      "main_cause": cause, "main_cause_text": CAUSE_TEXT.get(cause)})
    depts.sort(key=lambda d: (-d["late"], d["main_cause"] is None, -d["near_deadline"], -d["open"],
                              d["department_id"] or ""))
    return {
        "summary": {**counts(normal), "escalated": sum(t.escalation_level > 0 for t in normal),
                    "sensitive_open": len(tickets) - len(normal)},
        "departments": depts,
        "stages": sorted(({"status": s, "open": len(r), "average_wait_hours": waiting_hours(r)}
                          for s, r in by_stage.items()), key=lambda s: -s["average_wait_hours"]),
        "talukas": sorted(({"taluka": k, **counts(r)} for k, r in by_taluka.items()),
                          key=lambda t: (-t["late"], -t["near_deadline"], -t["open"], t["taluka"])),
    }


async def bottlenecks(db: AsyncSession) -> dict:
    now = await business_now(db)
    entered = (select(GrievanceStatusHistory.grievance_id, func.max(GrievanceStatusHistory.created_at).label("since"))
               .group_by(GrievanceStatusHistory.grievance_id).subquery())
    rows = (await db.execute(
        select(Grievance.department_id, Grievance.taluka, Grievance.status, Grievance.sla_due_at, Category.sla_days,
               func.coalesce(entered.c.since, Grievance.created_at), Grievance.escalation_level, Grievance.sensitive)
        .join(Category, Category.category_id == Grievance.category_id)
        .outerjoin(entered, entered.c.grievance_id == Grievance.grievance_id)
        .where(Grievance.status.in_(OPEN)))).all()
    names = dict((await db.execute(select(Department.department_id, Department.department_name))).tuples().all())
    staffed = set((await db.scalars(select(StaffUser.department_id).where(
        StaffUser.role == "OFFICER", StaffUser.is_active.is_(True), StaffUser.department_id.is_not(None)))).all())
    return {"as_of": now, **summarise([OpenTicket(*r) for r in rows], now, names, staffed),
            "repeated_problems": await _repeated(db, now), "past_cases": await _past_cases(db, names)}


async def _repeated(db: AsyncSession, now: datetime) -> list[dict]:
    """Same problem type in the same taluka, 3 or more times in 30 days (same limits as the Prediction agent)."""
    s = get_settings()
    n = func.count().label("n")
    rows = (await db.execute(
        select(Category.subcategory, Grievance.taluka, n)
        .join(Category, Category.category_id == Grievance.category_id)
        .where(Grievance.sensitive.is_(False), Grievance.taluka.is_not(None),
               Grievance.created_at >= now - timedelta(days=s.recurrence_days))
        .group_by(Category.subcategory, Grievance.taluka).having(n >= s.recurrence_count)
        .order_by(n.desc(), Grievance.taluka).limit(10))).all()
    return [{"problem": p, "taluka": t, "count": c, "days": s.recurrence_days} for p, t, c in rows]


async def _past_cases(db: AsyncSession, names: dict[str, str]) -> dict:
    """Which departments were late in the organisers' synthetic history (finished cases only)."""
    h = GrievanceHistory
    days = h.resolution_date - h.submission_date
    rows = (await db.execute(
        select(h.department_id, func.count(), func.sum(case((days > h.sla_days, 1), else_=0)),
               func.avg(cast(days, Integer)))
        .where(h.resolution_date.is_not(None), h.sensitive.is_(False)).group_by(h.department_id))).all()
    out = [{"department_id": d, "department": names.get(d), "finished": n, "late": int(late),
            "late_share": round(int(late) / n, 3), "average_days": round(float(avg), 1)} for d, n, late, avg in rows]
    return {"note": "Organisers' synthetic history, not real government data",
            "departments": sorted(out, key=lambda x: (-x["late_share"], x["department_id"]))}


async def hotspots(db: AsyncSession, *, department_id: str | None = None, min_cell: int = 1) -> dict:
    """Open tickets per taluka for the map. department_id limits it to one department (duty officers)."""
    now = await business_now(db)
    query = (select(Grievance.taluka, Category.subcategory, Category.sla_days, Grievance.sla_due_at)
             .join(Category, Category.category_id == Grievance.category_id)
             .where(Grievance.sensitive.is_(False), Grievance.taluka.in_(list(CENTRES)), Grievance.status.in_(OPEN)))
    if department_id is not None:
        query = query.where(Grievance.department_id == department_id)
    cells: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for taluka, problem, sla_days, due in (await db.execute(query)).all():
        cells[taluka][problem].append(deadline_state(now, due, sla_days))
    spots = []
    for taluka, problems in cells.items():
        shown = {p: states for p, states in problems.items() if len(states) >= min_cell}
        if not shown:
            continue
        lat, lng = CENTRES[taluka]
        states = [s for v in shown.values() for s in v]
        top = sorted(shown.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:3]
        spots.append({"taluka": taluka, "lat": lat, "lng": lng, "open": len(states), "late": states.count("late"),
                      "near_deadline": states.count("near"),
                      "top_problems": [{"problem": p, "open": len(v)} for p, v in top]})
    spots.sort(key=lambda s: (-s["open"], -s["late"], s["taluka"]))
    return {"as_of": now, "position": "taluka town centre (approximate), never a citizen's address", "spots": spots}
