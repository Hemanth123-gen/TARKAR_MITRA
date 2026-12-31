"""Search complaints and relevant knowledge.

Step 2: keyword + filter search over the 800 historical cases.
Staff login required (officers, supervisors). Step 5 adds meaning-based search (bge-m3 + pgvector).
"""
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.database.repositories import reference_repository as repo
from app.dependencies import DbSession, require_roles
from app.schemas.reference import HistoryPage

router = APIRouter(prefix="/search", tags=["search"],
                   dependencies=[Depends(require_roles("OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"))])


@router.get("/history", response_model=HistoryPage)
async def search_history(
    db: DbSession,
    category_id: Annotated[str | None, Query(max_length=10)] = None,
    department_id: Annotated[str | None, Query(max_length=10)] = None,
    taluka: Annotated[str | None, Query(max_length=60)] = None,
    status: Annotated[str | None, Query(max_length=20)] = None,
    q: Annotated[
        str | None, Query(min_length=2, max_length=100, description="Words in the complaint text")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    total, items = await repo.search_history(
        db, category_id=category_id, department_id=department_id, taluka=taluka,
        status=status, text=q, limit=limit, offset=offset,
    )
    return HistoryPage(total=total, limit=limit, offset=offset, items=list(items))
