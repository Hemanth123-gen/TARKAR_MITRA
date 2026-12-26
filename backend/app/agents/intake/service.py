"""Connects intake to backend services: loads the category list + talukas from the official tables."""
from __future__ import annotations

from sqlalchemy import distinct, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.intake import prompts
from app.agents.intake.schemas import ollama_schema
from app.core import talukas as taluka_names
from app.database.models import Category, GrievanceHistory

_REF: dict = {}  # filled once per process; the Category Master changes only on a data reload


async def load_reference(db: AsyncSession) -> dict:
    if not _REF:
        cats = (await db.scalars(select(Category).order_by(Category.category_id))).all()
        talukas = sorted((await db.scalars(select(distinct(GrievanceHistory.broad_location_taluka)))).all())
        _REF.update({
            "category_ids": [c.category_id for c in cats],
            "category_names": {c.category_id: f"{c.category}: {c.subcategory}" for c in cats},
            "category_departments": {c.category_id: c.responsible_department_id for c in cats},
            "talukas": talukas,
            "system": prompts.SYSTEM.format(
                categories="\n".join(f"{c.category_id} = {c.category}: {c.subcategory}" for c in cats),
                talukas=taluka_names.prompt_list(talukas)),
            "schema": ollama_schema([c.category_id for c in cats], talukas),
        })
    return _REF
