"""A3: open cases escalated by the OLD rule (up to level 3, no level deadline) are never picked up by the new
escalation checker (it needs level_due_at). This one-time update brings them into the new flow:

  - escalation_level >= 2 (top level or the old level 3) and late    -> needs_human = true
                                                                        + one HUMAN_INTERVENTION alert for the leads
  - escalation_level = 1, no level deadline, late                     -> the supervisor's deadline starts now
                                                                        (the category's first escalation hours,
                                                                        else 24 h) and the supervisor owns it;
                                                                        the normal checker continues

Only OPEN cases. created_at (first submission) and sla_due_at (original deadline) are not touched, no status
changes, nothing is closed. Running it again changes nothing (each part only matches cases not yet updated).
The audit log is hash-chained, so it is not written from SQL; the alert and the case's flag record the step.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-30
"""
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

# one-time data correction (plain SQL, no values from outside)
STATEMENTS = [
    """
        INSERT INTO alerts (grievance_id, kind, level, audience, department_id, message, district_id)
        SELECT g.grievance_id, 'HUMAN_INTERVENTION', 3,
               CASE WHEN g.sensitive THEN 'SENSITIVE_OFFICER' ELSE 'LEADS' END, g.department_id,
               CASE WHEN g.sensitive
                    THEN 'Sensitive ticket ' || g.grievance_id || ': top-level deadline passed. Human intervention.'
                    ELSE g.grievance_id || ': escalated to the top level earlier and still late. '
                         || 'Human intervention needed now.' END,
               g.district_id
        FROM grievances g
        WHERE g.status IN ('SUBMITTED', 'ROUTED', 'HUMAN_REVIEW', 'ASSIGNED', 'IN_PROGRESS', 'REOPENED')
          AND g.escalation_level >= 2 AND NOT g.needs_human
          AND g.level_due_at IS NULL AND g.sla_due_at < now()
        ON CONFLICT ON CONSTRAINT uq_alert_once DO NOTHING
    """,
    """
        UPDATE grievances SET needs_human = true
        WHERE status IN ('SUBMITTED', 'ROUTED', 'HUMAN_REVIEW', 'ASSIGNED', 'IN_PROGRESS', 'REOPENED')
          AND escalation_level >= 2 AND NOT needs_human
          AND level_due_at IS NULL AND sla_due_at < now()
    """,
    """
        UPDATE grievances
        SET level_due_at = now() + make_interval(hours => COALESCE((escalation_hours ->> 0)::int, 24)),
            escalated_to = COALESCE(escalated_to,
                                    (SELECT id FROM staff_users WHERE username = 'supervisor' AND is_active))
        WHERE status IN ('SUBMITTED', 'ROUTED', 'HUMAN_REVIEW', 'ASSIGNED', 'IN_PROGRESS', 'REOPENED')
          AND escalation_level = 1 AND NOT needs_human
          AND level_due_at IS NULL AND sla_due_at < now()
    """,
]


def upgrade() -> None:
    for sql in STATEMENTS:
        op.execute(sql)


def downgrade() -> None:
    pass  # a data correction: the flags and deadlines it set are kept (they are real case history)
