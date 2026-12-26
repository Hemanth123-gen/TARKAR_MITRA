"""Database queries for the official reference tables (read-only)."""
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Category, Department, GrievanceHistory


async def list_categories(db: AsyncSession) -> Sequence[Category]:
    return (await db.scalars(select(Category).order_by(Category.category_id))).all()


async def get_category(db: AsyncSession, category_id: str) -> Category | None:
    return await db.get(Category, category_id)


async def list_departments(db: AsyncSession) -> Sequence[Department]:
    return (await db.scalars(select(Department).order_by(Department.department_id))).all()


async def get_department(db: AsyncSession, department_id: str) -> Department | None:
    return await db.get(Department, department_id)


async def search_history(
    db: AsyncSession,
    *,
    category_id: str | None,
    department_id: str | None,
    taluka: str | None,
    status: str | None,
    text: str | None,
    limit: int,
    offset: int,
) -> tuple[int, Sequence[GrievanceHistory]]:
    query = select(GrievanceHistory)
    if category_id:
        query = query.where(GrievanceHistory.category_id == category_id)
    if department_id:
        query = query.where(GrievanceHistory.department_id == department_id)
    if taluka:
        query = query.where(GrievanceHistory.broad_location_taluka == taluka)
    if status:
        query = query.where(GrievanceHistory.status == status)
    if text:  # bound parameter: safe from SQL injection
        query = query.where(GrievanceHistory.complaint_text.ilike(f"%{text}%"))
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = await db.scalars(
        query.order_by(GrievanceHistory.submission_date.desc(), GrievanceHistory.grievance_id)
        .limit(limit)
        .offset(offset)
    )
    return total or 0, rows.all()
