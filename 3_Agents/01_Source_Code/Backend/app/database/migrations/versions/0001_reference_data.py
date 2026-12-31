"""Official reference tables + pgvector extension.

Revision ID: 0001
Revises:
Create Date: 2026-12-25
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

DISTRICT = sa.Column("district_id", sa.String(32), nullable=False, server_default="NANDED-DEMO")


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "departments",
        sa.Column("department_id", sa.String(10), primary_key=True),
        sa.Column("department_name", sa.Text, nullable=False),
        sa.Column("service_scope", sa.Text, nullable=False),
        sa.Column("jurisdiction_type", sa.Text, nullable=False),
        sa.Column("jurisdiction_mapping", sa.Text, nullable=False),
        sa.Column("contact_email_demo", sa.Text, nullable=False),
        sa.Column("contact_channel", sa.Text, nullable=False),
        sa.Column("mock_webhook_id", sa.Text, nullable=False),
        sa.Column("is_real_contact", sa.Boolean, nullable=False),
        sa.Column("notes", sa.Text, nullable=False),
        DISTRICT.copy(),
    )

    op.create_table(
        "categories",
        sa.Column("category_id", sa.String(10), primary_key=True),
        sa.Column("category", sa.Text, nullable=False),
        sa.Column("subcategory", sa.Text, nullable=False),
        sa.Column(
            "responsible_department_id",
            sa.String(10),
            sa.ForeignKey("departments.department_id"),
            nullable=False,
        ),
        sa.Column("responsible_department", sa.Text, nullable=False),
        sa.Column("default_assignee", sa.Text, nullable=False),
        sa.Column("sla_days", sa.Integer, nullable=False),
        sa.Column("sensitive", sa.Boolean, nullable=False),
        sa.Column("identity_hiding", sa.Boolean, nullable=False),
        sa.Column("default_priority", sa.String(16), nullable=False),
        sa.Column("auto_resolution_allowed", sa.Boolean, nullable=False),
        sa.Column("policy_note", sa.Text, nullable=False),
        DISTRICT.copy(),
        sa.CheckConstraint("sla_days > 0", name="ck_categories_sla_positive"),
    )

    op.create_table(
        "grievance_history",
        sa.Column("grievance_id", sa.String(20), primary_key=True),
        sa.Column("complaint_text", sa.Text, nullable=False),
        sa.Column("category_id", sa.String(10), sa.ForeignKey("categories.category_id"), nullable=False),
        sa.Column("category", sa.Text, nullable=False),
        sa.Column("subcategory", sa.Text, nullable=False),
        sa.Column("department_id", sa.String(10), sa.ForeignKey("departments.department_id"), nullable=False),
        sa.Column("broad_location_taluka", sa.Text, nullable=False),
        sa.Column("broad_location_locality", sa.Text, nullable=False),
        sa.Column("submission_date", sa.Date, nullable=False),
        sa.Column("resolution_date", sa.Date, nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("resolution_text", sa.Text, nullable=False),
        sa.Column("citizen_feedback", sa.Text, nullable=False),
        sa.Column("priority", sa.String(16), nullable=False),
        sa.Column("sla_days", sa.Integer, nullable=False),
        sa.Column("sensitive", sa.Boolean, nullable=False),
        sa.Column("identity_hiding", sa.Boolean, nullable=False),
        sa.Column("resolution_actor", sa.String(20), nullable=False),
        sa.Column("ai_auto_closed", sa.Boolean, nullable=False),
        sa.Column("data_origin", sa.String(20), nullable=False),
        DISTRICT.copy(),
    )
    for col in ("category_id", "department_id", "broad_location_taluka", "submission_date", "status"):
        op.create_index(f"ix_grievance_history_{col}", "grievance_history", [col])

    op.create_table(
        "dataset_loads",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("file_name", sa.Text, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("row_count", sa.Integer, nullable=False),
        sa.Column("loaded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("dataset_loads")
    op.drop_table("grievance_history")
    op.drop_table("categories")
    op.drop_table("departments")
