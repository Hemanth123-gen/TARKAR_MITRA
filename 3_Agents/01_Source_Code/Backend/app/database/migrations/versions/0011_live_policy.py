"""Extension 01: live policy and schema changes (versioned local rules, new intake questions).

Additive only (plan rule 4): three new tables and defaulted columns on grievances; nothing existing changes.

  policy_versions        one row per ACTIVATED snapshot (V1 = the original dataset, then V2, V3, V4 ...);
                         the complete snapshot is kept as JSON, so the rules in force at any time can be shown
  policy_import_log      every attempt, accepted / rejected / repeated, with the problems found (version log)
  grievance_policy_changes  what a version changed on one open case (before / after); unique per
                         (grievance, version), so applying the same update twice never changes a case twice

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-29
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "policy_versions",
        sa.Column("version", sa.String(10), primary_key=True),
        sa.Column("status", sa.String(12), nullable=False),  # ACTIVE / SUPERSEDED
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("file_digests", JSONB, nullable=False, server_default="{}"),
        sa.Column("snapshot", JSONB, nullable=False),
        sa.Column("summary", JSONB, nullable=False, server_default="{}"),
        sa.Column("activated_by", sa.String(60), nullable=True),
        sa.Column("activated_at", TS, nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('ACTIVE','SUPERSEDED')", name="ck_policy_version_status"),
    )
    op.create_index("ux_policy_versions_one_active", "policy_versions", ["status"], unique=True,
                    postgresql_where=sa.text("status = 'ACTIVE'"))
    op.create_table(
        "policy_import_log",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("version", sa.String(20), nullable=False),
        sa.Column("digest", sa.String(64), nullable=True),
        sa.Column("outcome", sa.String(16), nullable=False),  # ACTIVATED / REJECTED / ALREADY_ACTIVE / CHECKED
        sa.Column("problems", JSONB, nullable=False, server_default="[]"),
        sa.Column("summary", JSONB, nullable=False, server_default="{}"),
        sa.Column("actor", sa.String(60), nullable=True),
        sa.Column("at", TS, nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "grievance_policy_changes",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("grievance_id", sa.String(20), sa.ForeignKey("grievances.grievance_id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("version", sa.String(10), nullable=False),
        sa.Column("before", JSONB, nullable=False),
        sa.Column("after", JSONB, nullable=False),
        sa.Column("at", TS, nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("grievance_id", "version", name="uq_grievance_policy_change"),
    )
    for _name, col in [
        ("answers", sa.Column("answers", JSONB, nullable=False, server_default="{}")),
        ("missing_fields", sa.Column("missing_fields", JSONB, nullable=False, server_default="[]")),
        ("invalid_fields", sa.Column("invalid_fields", JSONB, nullable=False, server_default="[]")),
        ("policy_version_applied", sa.Column("policy_version_applied", sa.String(10), nullable=True)),
        ("review_required", sa.Column("review_required", sa.Boolean, nullable=False, server_default="false")),
        ("review_reasons", sa.Column("review_reasons", JSONB, nullable=False, server_default="[]")),
        ("evidence_mode", sa.Column("evidence_mode", sa.String(20), nullable=True)),
        ("escalation_hours", sa.Column("escalation_hours", JSONB, nullable=True)),
    ]:
        op.add_column("grievances", col)


def downgrade() -> None:
    for col in ("escalation_hours", "evidence_mode", "review_reasons", "review_required", "policy_version_applied",
                "invalid_fields", "missing_fields", "answers"):
        op.drop_column("grievances", col)
    op.drop_table("grievance_policy_changes")
    op.drop_table("policy_import_log")
    op.drop_index("ux_policy_versions_one_active", "policy_versions")
    op.drop_table("policy_versions")
