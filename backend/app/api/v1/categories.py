"""Return the official complaint category list (Category Master)."""
from fastapi import APIRouter, HTTPException

from app.dependencies import DbSession
from app.schemas.reference import CategoryOut
from app.services import category_service

router = APIRouter(prefix="/categories", tags=["reference data"])


@router.get("", response_model=list[CategoryOut])
async def list_categories(db: DbSession):
    return await category_service.list_categories(db)


@router.get("/protected", response_model=dict[str, list[str]])
async def protected_categories(db: DbSession):
    """Sensitive and identity-hiding category IDs, derived from the master's flags."""
    return await category_service.protected_category_ids(db)


@router.get("/{category_id}", response_model=CategoryOut)
async def get_category(category_id: str, db: DbSession):
    category = await category_service.get_category(db, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found")
    return category
