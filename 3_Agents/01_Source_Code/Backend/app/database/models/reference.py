"""Official reference tables, loaded unchanged from the organisers' CSV files.

Column names are kept exactly as in the CSVs (dataset rule: keep IDs and fields unchanged).
"""
from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, Computed, Date, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models.base import DEFAULT_DISTRICT_ID, Base


class Department(Base):
    __tablename__ = "departments"

    department_id: Mapped[str] = mapped_column(String(10), primary_key=True)
    department_name: Mapped[str] = mapped_column(Text)
    service_scope: Mapped[str] = mapped_column(Text)
    jurisdiction_type: Mapped[str] = mapped_column(Text)
    jurisdiction_mapping: Mapped[str] = mapped_column(Text)
    contact_email_demo: Mapped[str] = mapped_column(Text)  # .invalid demo address, never contacted
    contact_channel: Mapped[str] = mapped_column(Text)
    mock_webhook_id: Mapped[str] = mapped_column(Text)  # mapped to our own n8n, never called directly
    is_real_contact: Mapped[bool] = mapped_column(Boolean)
    notes: Mapped[str] = mapped_column(Text)
    district_id: Mapped[str] = mapped_column(String(32), default=DEFAULT_DISTRICT_ID)


class Category(Base):
    __tablename__ = "categories"

    category_id: Mapped[str] = mapped_column(String(10), primary_key=True)
    category: Mapped[str] = mapped_column(Text)
    subcategory: Mapped[str] = mapped_column(Text)
    responsible_department_id: Mapped[str] = mapped_column(ForeignKey("departments.department_id"))
    responsible_department: Mapped[str] = mapped_column(Text)
    default_assignee: Mapped[str] = mapped_column(Text)
    sla_days: Mapped[int] = mapped_column(Integer)
    sensitive: Mapped[bool] = mapped_column(Boolean)
    identity_hiding: Mapped[bool] = mapped_column(Boolean)
    default_priority: Mapped[str] = mapped_column(String(16))
    auto_resolution_allowed: Mapped[bool] = mapped_column(Boolean)
    policy_note: Mapped[str] = mapped_column(Text)
    district_id: Mapped[str] = mapped_column(String(32), default=DEFAULT_DISTRICT_ID)


class GrievanceHistory(Base):
    """800 synthetic past cases. Read-only evidence for RAG, duplicates and prediction."""

    __tablename__ = "grievance_history"

    grievance_id: Mapped[str] = mapped_column(String(20), primary_key=True)
    complaint_text: Mapped[str] = mapped_column(Text)
    category_id: Mapped[str] = mapped_column(ForeignKey("categories.category_id"), index=True)
    category: Mapped[str] = mapped_column(Text)
    subcategory: Mapped[str] = mapped_column(Text)
    department_id: Mapped[str] = mapped_column(ForeignKey("departments.department_id"), index=True)
    broad_location_taluka: Mapped[str] = mapped_column(Text, index=True)
    broad_location_locality: Mapped[str] = mapped_column(Text)
    submission_date: Mapped[date] = mapped_column(Date, index=True)
    resolution_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    resolution_text: Mapped[str] = mapped_column(Text)
    citizen_feedback: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(16))
    sla_days: Mapped[int] = mapped_column(Integer)
    sensitive: Mapped[bool] = mapped_column(Boolean)
    identity_hiding: Mapped[bool] = mapped_column(Boolean)
    resolution_actor: Mapped[str] = mapped_column(String(20))
    ai_auto_closed: Mapped[bool] = mapped_column(Boolean)
    data_origin: Mapped[str] = mapped_column(String(20))
    district_id: Mapped[str] = mapped_column(String(32), default=DEFAULT_DISTRICT_ID)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1024), nullable=True)  # bge-m3
    search_tsv: Mapped[str | None] = mapped_column(
        TSVECTOR, Computed("to_tsvector('simple'::regconfig, complaint_text)", persisted=True)
    )

    __table_args__ = (
        Index("ix_grievance_history_embedding", "embedding", postgresql_using="hnsw",
              postgresql_ops={"embedding": "vector_cosine_ops"}),
        Index("ix_grievance_history_search_tsv", "search_tsv", postgresql_using="gin"),
    )


class DatasetLoad(Base):
    """Proof of which official file (by SHA-256) was loaded and when."""

    __tablename__ = "dataset_loads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    file_name: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    row_count: Mapped[int] = mapped_column(Integer)
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
