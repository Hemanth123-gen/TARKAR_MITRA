"""Extension 02: instructions found inside a complaint (treated as text, never followed).

Additive only: one defaulted JSONB column on grievances with the kinds found (e.g. ["ADMIN_ACCESS"]), shown to the
officer as a marker. The reason is also written to the audit log (action INSTRUCTIONS_IGNORED).

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-30
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("grievances", sa.Column("injection_flags", JSONB, nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("grievances", "injection_flags")
