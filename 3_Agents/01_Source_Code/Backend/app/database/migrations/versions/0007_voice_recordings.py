"""Voice recordings (encrypted), deleted after 30 days.

Additive only (plan rule 4): one new table.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-27
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "voice_recordings",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("session_id", sa.String(length=32), nullable=False),
        sa.Column("turn", sa.SmallInteger(), nullable=False),
        sa.Column("draft_id", sa.String(length=32), nullable=True),
        sa.Column("grievance_id", sa.String(length=20), nullable=True),
        sa.Column("language", sa.String(length=5), nullable=False),
        sa.Column("seconds", sa.Numeric(6, 2), nullable=False),
        sa.Column("audio_enc", sa.Text(), nullable=False),
        sa.Column("transcript_enc", sa.Text(), nullable=True),
        sa.Column("stt_engine", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["grievance_id"], ["grievances.grievance_id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for col in ("session_id", "draft_id", "grievance_id", "created_at"):
        op.create_index(op.f(f"ix_voice_recordings_{col}"), "voice_recordings", [col])


def downgrade() -> None:
    op.drop_table("voice_recordings")
