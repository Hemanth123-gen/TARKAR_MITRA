"""Return department information and mappings."""
from fastapi import APIRouter, HTTPException

from app.dependencies import DbSession
from app.schemas.reference import DepartmentOut
from app.services import department_service

router = APIRouter(prefix="/departments", tags=["reference data"])


@router.get("", response_model=list[DepartmentOut])
async def list_departments(db: DbSession):
    return await department_service.list_departments(db)


@router.get("/{department_id}", response_model=DepartmentOut)
async def get_department(department_id: str, db: DbSession):
    department = await department_service.get_department(db, department_id)
    if department is None:
        raise HTTPException(status_code=404, detail="Department not found")
    return department
