"""Extension 06: load the cases (live complaints + official history), run the recurring-hotspot rules, attach the
officer's latest decision. Sensitive categories are never included."""
from __future__ import annotations

from datetime import UTC, datetime, time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_now
from app.core.unit_of_work import UnitOfWork
from app.database.models import Category, Grievance, GrievanceHistory, GrievanceStatusHistory, HotspotReview
from app.hotspots.recurring import Case, analyse


def _day(d) -> datetime:
    return datetime.combine(d, time(9, 0), tzinfo=UTC)


async def _cases(db: AsyncSession) -> tuple[list[Case], dict[str, str]]:
    cats = {c.category_id: c for c in (await db.scalars(select(Category))).all()}
    protected = {cid for cid, c in cats.items() if c.sensitive or c.identity_hiding}
    fixed_at = (select(GrievanceStatusHistory.grievance_id, func.max(GrievanceStatusHistory.created_at).label("at"))
                .where(GrievanceStatusHistory.to_status.in_(("RESOLVED", "CLOSED")))
                .group_by(GrievanceStatusHistory.grievance_id).subquery())
    live = (await db.execute(
        select(Grievance.grievance_id, Grievance.category_id, Grievance.taluka, Grievance.locality,
               Grievance.created_at, Grievance.status, fixed_at.c.at)
        .outerjoin(fixed_at, fixed_at.c.grievance_id == Grievance.grievance_id)
        .where(Grievance.sensitive.is_(False), Grievance.taluka.is_not(None), Grievance.locality.is_not(None),
               Grievance.category_id.not_in(protected)))).all()
    out = [Case(gid, cid, cats[cid].subcategory, taluka, loc, created,
                at if status in ("RESOLVED", "CLOSED") else None, status, "live")
           for gid, cid, taluka, loc, created, status, at in live]
    past = (await db.scalars(select(GrievanceHistory).where(GrievanceHistory.sensitive.is_(False),
                                                            GrievanceHistory.identity_hiding.is_(False),
                                                            GrievanceHistory.category_id.not_in(protected)))).all()
    out += [Case(h.grievance_id, h.category_id, h.subcategory, h.broad_location_taluka, h.broad_location_locality,
                 _day(h.submission_date), _day(h.resolution_date) if h.resolution_date else None, h.status, "history")
            for h in past]
    return out, {cid: c.responsible_department_id for cid, c in cats.items()}


async def recurring(db: AsyncSession, department_id: str | None = None, taluka: str | None = None) -> dict:
    """department_id: only hotspots about this department's problems (duty officers). taluka: one taluka only."""
    cases, owner = await _cases(db)
    if taluka:
        cases = [c for c in cases if c.taluka == taluka]
    result = analyse(cases, await business_now(db))
    if department_id is not None:
        mine = {cid for cid, d in owner.items() if d == department_id}
        result["recurring"] = [r for r in result["recurring"] if set(r["problems"]) & mine]
        result["one_incident_many_reports"] = [s for s in result["one_incident_many_reports"]
                                               if s["incident"]["category_id"] in mine]
    latest: dict[str, HotspotReview] = {}
    for r in (await db.scalars(select(HotspotReview).order_by(HotspotReview.id))).all():
        latest[r.hotspot_key] = r
    for h in result["recurring"]:
        h["departments"] = sorted({owner.get(p) for p in h["problems"] if owner.get(p)})
        r = latest.get(h["key"])
        h["review"] = ({"decision": r.decision, "note": r.note, "at": r.decided_at} if r else None)
    return result


async def review(db: AsyncSession, key: str, decision: str, note: str | None, actor_id: str,
                 department_id: str | None) -> dict:
    data = await recurring(db, department_id)
    spot = next((h for h in data["recurring"] if h["key"] == key), None)
    if spot is None:
        return {}
    async with UnitOfWork(db) as uow:
        db.add(HotspotReview(hotspot_key=key, place=spot["place"], problems=",".join(spot["problems"]),
                             decision=decision, note=(note or "").strip()[:500] or None, decided_by=actor_id))
        await uow.audit(actor_type="HUMAN", actor_id=actor_id, action=f"HOTSPOT_INSPECTION_{decision}",
                        record_type="hotspot", record_id=key,
                        summary=f"{spot['place']} ({', '.join(spot['problems'])}): proposed '{spot['proposed_action']}'"
                                f" {decision.lower()} by an officer. Cases: "
                                + ", ".join(cid for i in spot["incidents"] for cid in i["case_ids"])[:600])
    return spot
