"""Citizen accounts (optional): age, gender (encrypted), sign-up time, and 30-day login sessions.

Additive only (plan rule 4): three nullable columns and one new table; nothing existing changes.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-29
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("citizens", sa.Column("age", sa.SmallInteger(), nullable=True))
    op.add_column("citizens", sa.Column("gender_enc", sa.Text(), nullable=True))
    op.add_column("citizens", sa.Column("registered_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint("ck_citizens_age_adult", "citizens", "age IS NULL OR age BETWEEN 18 AND 120")
    op.create_table(
        "citizen_sessions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("citizen_id", UUID(as_uuid=True), sa.ForeignKey("citizens.id"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("family_id", UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_citizen_sessions_citizen_id", "citizen_sessions", ["citizen_id"])
    op.create_index("ix_citizen_sessions_family_id", "citizen_sessions", ["family_id"])


def downgrade() -> None:
    op.drop_table("citizen_sessions")
    op.drop_constraint("ck_citizens_age_adult", "citizens")
    for col in ("registered_at", "gender_enc", "age"):
        op.drop_column("citizens", col)
