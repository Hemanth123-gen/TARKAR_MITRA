"""Live screen updates: Postgres tells every API copy when a ticket changes or an alert is raised.

Additive only (plan rule 4): two triggers, no table changes. NOTIFY is sent only when the transaction commits,
and carries IDs only (no complaint text, no citizen data).

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-27
"""
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION notify_ticket_event() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM pg_notify('takrar_events', json_build_object(
                'type', 'ticket', 'grievance_id', NEW.grievance_id, 'status', NEW.to_status)::text);
            RETURN NULL;
        END $$""")
    op.execute("""
        CREATE FUNCTION notify_alert_event() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM pg_notify('takrar_events', json_build_object(
                'type', 'alert', 'grievance_id', NEW.grievance_id, 'alert_id', NEW.id, 'kind', NEW.kind,
                'level', NEW.level)::text);
            RETURN NULL;
        END $$""")
    op.execute("CREATE TRIGGER trg_notify_ticket AFTER INSERT ON grievance_status_history "
               "FOR EACH ROW EXECUTE FUNCTION notify_ticket_event()")
    op.execute("CREATE TRIGGER trg_notify_alert AFTER INSERT ON alerts "
               "FOR EACH ROW EXECUTE FUNCTION notify_alert_event()")


def downgrade() -> None:
    op.execute("DROP TRIGGER trg_notify_alert ON alerts")
    op.execute("DROP TRIGGER trg_notify_ticket ON grievance_status_history")
    op.execute("DROP FUNCTION notify_alert_event()")
    op.execute("DROP FUNCTION notify_ticket_event()")
