"""Extension 03: linked tasks across departments under one grievance, transfers and hand-off loops.

Additive only:
  grievance_tasks   one row per task: number under the grievance, title, department, owner, deadline, status
                    (OPEN / IN_PROGRESS / DONE / STOPPED), the task numbers it waits for, required flag, notes
  task_transfers    every transfer (and every stopped loop / senior assignment) with who, from, to, why, when
  alert kind        HANDOFF_LOOP (a task bounced back without progress: a senior officer takes it)

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-30
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None
TS = sa.DateTime(timezone=True)
KINDS_OLD = "kind IN ('SLA_WARNING','SLA_BREACH','ESCALATED','HUMAN_INTERVENTION','CITIZEN_SILENT')"
KINDS_NEW = "kind IN ('SLA_WARNING','SLA_BREACH','ESCALATED','HUMAN_INTERVENTION','CITIZEN_SILENT','HANDOFF_LOOP')"


def upgrade() -> None:
    op.create_table(
        "grievance_tasks",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("grievance_id", sa.String(20), sa.ForeignKey("grievances.grievance_id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("task_no", sa.SmallInteger, nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("department_id", sa.String(10), sa.ForeignKey("departments.department_id"), nullable=False,
                  index=True),
        sa.Column("owner_id", UUID(as_uuid=True), sa.ForeignKey("staff_users.id"), nullable=True),
        sa.Column("due_at", TS, nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="OPEN"),
        sa.Column("depends_on", JSONB, nullable=False, server_default="[]"),
        sa.Column("required", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("notes", JSONB, nullable=False, server_default="[]"),
        sa.Column("progress_at", TS, nullable=True),
        sa.Column("stopped_reason", sa.Text, nullable=True),
        sa.Column("created_at", TS, nullable=False, server_default=sa.func.now()),
        sa.Column("done_at", TS, nullable=True),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.UniqueConstraint("grievance_id", "task_no", name="uq_task_number"),
        sa.CheckConstraint("status IN ('OPEN','IN_PROGRESS','DONE','STOPPED')", name="ck_task_status"),
    )
    op.create_table(
        "task_transfers",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("task_id", sa.BigInteger, sa.ForeignKey("grievance_tasks.id", ondelete="CASCADE"), nullable=False,
                  index=True),
        sa.Column("kind", sa.String(12), nullable=False),        # TRANSFER / LOOP_STOPPED / ASSIGNED
        sa.Column("from_department", sa.String(10), nullable=True),
        sa.Column("to_department", sa.String(10), nullable=True),
        sa.Column("actor_id", sa.String(64), nullable=True),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("at", TS, nullable=False),
    )
    op.drop_constraint("ck_alert_kind", "alerts", type_="check")
    op.create_check_constraint("ck_alert_kind", "alerts", KINDS_NEW)


def downgrade() -> None:
    op.drop_constraint("ck_alert_kind", "alerts", type_="check")
    op.create_check_constraint("ck_alert_kind", "alerts", KINDS_OLD)
    op.drop_table("task_transfers")
    op.drop_table("grievance_tasks")
