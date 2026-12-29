"""Extension 06: an officer's decision on a proposed preventive inspection for a recurring hotspot.

Additive only: hotspot_reviews (one row per decision; the latest one counts). Nothing is scheduled automatically.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hotspot_reviews",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("hotspot_key", sa.String(32), nullable=False, index=True),
        sa.Column("place", sa.Text, nullable=False),
        sa.Column("problems", sa.Text, nullable=False),
        sa.Column("decision", sa.String(10), nullable=False),     # ACCEPTED / DISMISSED
        sa.Column("note", sa.Text, nullable=True),
        sa.Column("decided_by", sa.String(64), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("decision IN ('ACCEPTED','DISMISSED')", name="ck_hotspot_decision"),
    )


def downgrade() -> None:
    op.drop_table("hotspot_reviews")
