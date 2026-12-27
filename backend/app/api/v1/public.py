"""Public, aggregated data (class "Public" in the plan's data table): counts only, no personal data.

Behind the feature flag 'public_hotspot_map' (default OFF; admin switches it on in one click).
Sensitive categories are never shown, and a taluka/category cell with fewer than 3 tickets is hidden,
so nobody can be identified from a small number.
"""
from fastapi import APIRouter
from sqlalchemy import func, select

from app.core.talukas import CENTRES
from app.database.models import Category, Grievance
from app.dependencies import DbSession
from app.services.feature_flags import require_feature

router = APIRouter(prefix="/public", tags=["public (aggregated)"])
MIN_CELL = 3


@router.get("/hotspots", dependencies=[require_feature("public_hotspot_map")])
async def hotspots(db: DbSession):
    rows = (await db.execute(
        select(Grievance.taluka, Category.category, func.count().label("n"))
        .join(Category, Category.category_id == Grievance.category_id)
        .where(Grievance.sensitive.is_(False), Grievance.taluka.is_not(None),
               Grievance.status.not_in(["CLOSED"]))
        .group_by(Grievance.taluka, Category.category)
        .having(func.count() >= MIN_CELL)
        .order_by(func.count().desc())
    )).all()
    talukas: dict[str, dict] = {}
    for taluka, category, n in rows:
        t = talukas.setdefault(taluka, {"taluka": taluka, "open": 0, "top": [],
                                         **dict(zip(("lat", "lng"), CENTRES.get(taluka, (None, None)), strict=True))})
        t["open"] += n
        if len(t["top"]) < 3:
            t["top"].append({"category": category, "open": n})
    return {"note": "Open complaints per taluka (sensitive categories and cells under 3 are hidden)",
            "talukas": sorted(talukas.values(), key=lambda t: -t["open"])}
