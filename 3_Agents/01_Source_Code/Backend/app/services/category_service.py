"""Loads and serves the Category Master (the single source of truth for policy flags)."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Category
from app.database.repositories import reference_repository as repo


async def list_categories(db: AsyncSession) -> list[Category]:
    return list(await repo.list_categories(db))


async def get_category(db: AsyncSession, category_id: str) -> Category | None:
    return await repo.get_category(db, category_id)


async def protected_category_ids(db: AsyncSession) -> dict[str, list[str]]:
    """Sensitive / identity-hiding IDs, always DERIVED from the master's flags (never hard-coded)."""
    cats = await repo.list_categories(db)
    return {
        "sensitive": [c.category_id for c in cats if c.sensitive],
        "identity_hiding": [c.category_id for c in cats if c.identity_hiding],
    }
