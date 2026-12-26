"""Resolves department information and routing mappings."""
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Department
from app.database.repositories import reference_repository as repo


async def list_departments(db: AsyncSession) -> list[Department]:
    return list(await repo.list_departments(db))


async def get_department(db: AsyncSession, department_id: str) -> Department | None:
    return await repo.get_department(db, department_id)
