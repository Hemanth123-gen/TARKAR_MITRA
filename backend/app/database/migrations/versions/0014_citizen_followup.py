"""Extension 05: silent citizens. Reminders when the citizen does not reply; urgent silent cases go to a person.

Additive only:
  citizen_reminders   one row per reminder sent (unique per case + reminder key, so the job never sends twice)
  alert kind          CITIZEN_SILENT (an urgent case where the citizen never replied, for human attention)
Silence never closes a case: nothing here changes a status.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None
TS = sa.DateTime(timezone=True)
KINDS_OLD = "kind IN ('SLA_WARNING','SLA_BREACH','ESCALATED','HUMAN_INTERVENTION')"
KINDS_NEW = "kind IN ('SLA_WARNING','SLA_BREACH','ESCALATED','HUMAN_INTERVENTION','CITIZEN_SILENT')"


def upgrade() -> None:
    op.create_table(
        "citizen_reminders",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("grievance_id", sa.String(20), sa.ForeignKey("grievances.grievance_id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("kind", sa.String(10), nullable=False),          # CONFIRM (is it fixed?) / DETAILS (questions)
        sa.Column("reminder_key", sa.String(80), nullable=False),
        sa.Column("number", sa.SmallInteger, nullable=False),
        sa.Column("sent_at", TS, nullable=False),
        sa.UniqueConstraint("grievance_id", "reminder_key", name="uq_reminder_once"),
    )
    op.drop_constraint("ck_alert_kind", "alerts", type_="check")
    op.create_check_constraint("ck_alert_kind", "alerts", KINDS_NEW)


def downgrade() -> None:
    op.drop_constraint("ck_alert_kind", "alerts", type_="check")
    op.create_check_constraint("ck_alert_kind", "alerts", KINDS_OLD)
    op.drop_table("citizen_reminders")
