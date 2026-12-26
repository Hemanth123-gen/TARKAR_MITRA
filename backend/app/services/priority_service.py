"""Priority: 40% severity + 25% urgency + 25% people affected + 10% vulnerability.

People affected uses a capped log scale, so 40 pothole
reports still rank below 1 exposed live wire (plan test). When an officer confirms an incident group,
refresh_for_group() counts the DIFFERENT citizens who reported it (same phone once).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

LEVELS = ("LOW", "MEDIUM", "HIGH", "CRITICAL")


@dataclass(frozen=True)
class PriorityResult:
    score: float  # 0..100
    level: str
    explanation: str


def _scale_1_5(value: int | None) -> float | None:
    if value is None:
        return None
    return (min(max(value, 1), 5) - 1) / 4


def people_factor(people: int | None) -> float:
    people = max(people or 1, 1)
    return min(1.0, math.log10(people) / 3)  # 1 person = 0, 1000+ = 1


def compute(*, severity: int | None, urgency: int | None, people_affected: int | None, vulnerability: bool,
            danger_words: list[str], default_priority: str) -> PriorityResult:
    s, u = _scale_1_5(severity), _scale_1_5(urgency)
    if s is None or u is None:
        level = default_priority if default_priority in LEVELS else "MEDIUM"
        level = _raise_for_danger(level, danger_words)
        return PriorityResult(score=0.0, level=level, explanation=f"Category default {level} (no AI estimate yet)")
    score = 100 * (0.40 * s + 0.25 * u + 0.25 * people_factor(people_affected) + 0.10 * (1.0 if vulnerability else 0))
    level = "CRITICAL" if score >= 75 else "HIGH" if score >= 55 else "MEDIUM" if score >= 30 else "LOW"
    level = _raise_for_danger(level, danger_words)
    return PriorityResult(
        score=round(score, 2), level=level,
        explanation=(f"severity {severity}/5, urgency {urgency}/5, people {people_affected or 1}, "
                     f"vulnerable {'yes' if vulnerability else 'no'}"
                     + (f", danger words: {', '.join(danger_words)}" if danger_words else "")),
    )


def _raise_for_danger(level: str, danger_words: list[str]) -> str:
    if danger_words and LEVELS.index(level) < LEVELS.index("HIGH"):
        return "HIGH"
    return level


async def refresh_for_group(db, uow, group_id: int) -> list[str]:
    """After an officer CONFIRMS an incident group: people affected = number of DIFFERENT citizens who reported it
    (same phone counted once; each walk-in counts once), unless the AI's own estimate is higher.
    Priority may only go UP here. Runs inside the caller's transaction; each change is audited.
    Returns the IDs whose priority changed."""
    from sqlalchemy import select

    from app.database.models import Category, Grievance, IncidentGroupMember

    ids = (await db.scalars(select(IncidentGroupMember.grievance_id).where(
        IncidentGroupMember.group_id == group_id, IncidentGroupMember.status == "CONFIRMED"))).all()
    members = [g for g in [await db.get(Grievance, i, with_for_update=True, populate_existing=True) for i in ids] if g]
    reporters = len({str(g.citizen_id) if g.citizen_id else f"walkin:{g.grievance_id}" for g in members})
    changed = []
    for g in members:
        people = max(g.people_affected or 1, reporters)
        category = await db.get(Category, g.category_id)
        new = compute(severity=g.severity, urgency=g.urgency, people_affected=people, vulnerability=g.vulnerability,
                      danger_words=list(g.danger_words or []),
                      default_priority=category.default_priority if category else "MEDIUM")
        old_score = float(g.priority_score) if g.priority_score is not None else 0.0
        if LEVELS.index(new.level) < LEVELS.index(g.priority) or (new.level == g.priority and new.score <= old_score):
            continue  # never lower a priority
        before = g.priority
        g.priority, g.priority_score, g.people_affected = new.level, new.score, people
        g.version += 1
        changed.append(g.grievance_id)
        await uow.audit(actor_type="SYSTEM", actor_id="priority-service", action="PRIORITY_RAISED",
                        record_type="grievance", record_id=g.grievance_id,
                        summary=f"Confirmed incident group {group_id}: {reporters} different citizens reported it; "
                                f"priority {before} -> {new.level} ({new.explanation})")
    return changed
