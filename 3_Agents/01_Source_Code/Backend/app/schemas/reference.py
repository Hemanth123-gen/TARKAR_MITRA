"""API response shapes for reference data. Only safe fields are exposed."""
from datetime import date

from pydantic import BaseModel, ConfigDict


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category_id: str
    category: str
    subcategory: str
    responsible_department_id: str
    responsible_department: str
    default_assignee: str
    sla_days: int
    sensitive: bool
    identity_hiding: bool
    default_priority: str
    auto_resolution_allowed: bool
    policy_note: str


class DepartmentOut(BaseModel):
    """Demo e-mail and mock webhook ID are NOT exposed (rule N-NO-DATASET-CONTACTS)."""

    model_config = ConfigDict(from_attributes=True)

    department_id: str
    department_name: str
    service_scope: str
    jurisdiction_type: str
    jurisdiction_mapping: str


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    grievance_id: str
    complaint_text: str
    category_id: str
    department_id: str
    broad_location_taluka: str
    broad_location_locality: str
    submission_date: date
    resolution_date: date | None
    status: str
    priority: str
    sla_days: int
    sensitive: bool
    resolution_actor: str
    ai_auto_closed: bool
    data_origin: str


class HistoryPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[HistoryOut]
