"""A4: one more alert kind, POLICY_REVIEW: a rule update asks for an officer review of a case that is already
IN_PROGRESS (the work continues; the department is told). Additive only.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-30
"""
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None
KINDS_OLD = "kind IN ('SLA_WARNING','SLA_BREACH','ESCALATED','HUMAN_INTERVENTION','CITIZEN_SILENT','HANDOFF_LOOP')"
KINDS_NEW = ("kind IN ('SLA_WARNING','SLA_BREACH','ESCALATED','HUMAN_INTERVENTION','CITIZEN_SILENT','HANDOFF_LOOP',"
             "'POLICY_REVIEW')")


def upgrade() -> None:
    op.drop_constraint("ck_alert_kind", "alerts", type_="check")
    op.create_check_constraint("ck_alert_kind", "alerts", KINDS_NEW)


def downgrade() -> None:
    op.execute("DELETE FROM alerts WHERE kind = 'POLICY_REVIEW'")
    op.drop_constraint("ck_alert_kind", "alerts", type_="check")
    op.create_check_constraint("ck_alert_kind", "alerts", KINDS_OLD)
