"""Step 9 operations tables: SLA alerts, feature flags, mock department inbox (work orders from n8n).

Additive only (plan rule 4): new tables, nothing renamed or dropped.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-26
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alerts",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("grievance_id", sa.String(length=20), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("level", sa.SmallInteger(), nullable=False),
        sa.Column("audience", sa.String(length=20), nullable=False),
        sa.Column("department_id", sa.String(length=10), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("acknowledged_by", sa.String(length=64), nullable=True),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("district_id", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.grievance_id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("grievance_id", "kind", "level", name="uq_alert_once"),
        sa.CheckConstraint("kind IN ('SLA_WARNING','SLA_BREACH')", name="ck_alert_kind"),
        sa.CheckConstraint("audience IN ('DEPARTMENT','SENSITIVE_OFFICER')", name="ck_alert_audience"),
    )
    op.create_index("ix_alerts_grievance_id", "alerts", ["grievance_id"])
    op.create_index("ix_alerts_department_id", "alerts", ["department_id"])
    op.create_index("ix_alerts_created_at", "alerts", ["created_at"])

    op.create_table(
        "feature_flags",
        sa.Column("key", sa.String(length=60), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("updated_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )

    op.create_table(
        "department_inbox",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("department_id", sa.String(length=10), nullable=False),
        sa.Column("event_id", sa.String(length=80), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("grievance_id", sa.String(length=20), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id"),
    )
    op.create_index("ix_department_inbox_department_id", "department_inbox", ["department_id"])
    op.create_index("ix_department_inbox_grievance_id", "department_inbox", ["grievance_id"])


def downgrade() -> None:
    op.drop_table("department_inbox")
    op.drop_table("feature_flags")
    op.drop_table("alerts")
