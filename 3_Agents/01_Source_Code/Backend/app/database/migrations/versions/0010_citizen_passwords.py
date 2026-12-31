"""Citizen accounts with username + password (+ mobile number at login), no codes.

Additive only (plan rule 4): four nullable/defaulted columns; nothing existing changes.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-29
"""
import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("citizens", sa.Column("username", sa.String(40), nullable=True))
    op.add_column("citizens", sa.Column("password_hash", sa.Text(), nullable=True))
    op.add_column("citizens", sa.Column("failed_logins", sa.SmallInteger(), server_default="0", nullable=False))
    op.add_column("citizens", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ux_citizens_username", "citizens", ["username"], unique=True)


def downgrade() -> None:
    op.drop_index("ux_citizens_username", "citizens")
    for col in ("locked_until", "failed_logins", "password_hash", "username"):
        op.drop_column("citizens", col)
