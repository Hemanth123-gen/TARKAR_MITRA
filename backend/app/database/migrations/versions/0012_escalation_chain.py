"""Extension 07: reopening and escalating missed deadlines (duty officer -> supervisor -> senior officer).

Additive only: three defaulted columns on grievances, one history table, two more alert kinds.

  escalation_events   one row per processed trigger (dispute / missed deadline at a level); unique per
                      (grievance, trigger), so a trigger is never processed twice. Keeps the previous and the new
                      deadline and the reason, so the whole timeline stays under one complaint ID.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-30
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None
TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.add_column("grievances", sa.Column("escalated_to", UUID(as_uuid=True), sa.ForeignKey("staff_users.id"),
                                          nullable=True))
    op.add_column("grievances", sa.Column("level_due_at", TS, nullable=True))
    op.add_column("grievances", sa.Column("needs_human", sa.Boolean, nullable=False, server_default="false"))
    op.create_table(
        "escalation_events",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("grievance_id", sa.String(20), sa.ForeignKey("grievances.grievance_id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("trigger_key", sa.String(60), nullable=False),
        sa.Column("trigger", sa.String(20), nullable=False),          # DISPUTE / DEADLINE
        sa.Column("from_level", sa.SmallInteger, nullable=False),
        sa.Column("to_level", sa.SmallInteger, nullable=False),
        sa.Column("owner_id", UUID(as_uuid=True), sa.ForeignKey("staff_users.id"), nullable=True),
        sa.Column("previous_due", TS, nullable=True),
        sa.Column("new_due", TS, nullable=True),
        sa.Column("human_intervention", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("at", TS, nullable=False),
        sa.UniqueConstraint("grievance_id", "trigger_key", name="uq_escalation_trigger_once"),
    )
    op.drop_constraint("ck_alert_kind", "alerts", type_="check")
    op.create_check_constraint("ck_alert_kind", "alerts",
                               "kind IN ('SLA_WARNING','SLA_BREACH','ESCALATED','HUMAN_INTERVENTION')")
    # LEADS: escalation notices for the supervisor / senior officer (not the department queue)
    op.drop_constraint("ck_alert_audience", "alerts", type_="check")
    op.create_check_constraint("ck_alert_audience", "alerts", "audience IN ('DEPARTMENT','SENSITIVE_OFFICER','LEADS')")


def downgrade() -> None:
    op.drop_constraint("ck_alert_audience", "alerts", type_="check")
    op.create_check_constraint("ck_alert_audience", "alerts", "audience IN ('DEPARTMENT','SENSITIVE_OFFICER')")
    op.drop_constraint("ck_alert_kind", "alerts", type_="check")
    op.create_check_constraint("ck_alert_kind", "alerts", "kind IN ('SLA_WARNING','SLA_BREACH')")
    op.drop_table("escalation_events")
    for col in ("needs_human", "level_due_at", "escalated_to"):
        op.drop_column("grievances", col)
