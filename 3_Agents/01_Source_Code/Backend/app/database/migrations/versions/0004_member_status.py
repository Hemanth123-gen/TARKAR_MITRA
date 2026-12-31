"""Incident group members get their own status (AI never adds to a confirmed group without an officer).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-26
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "incident_group_members",
        sa.Column("status", sa.String(length=12), server_default="SUGGESTED", nullable=False),
    )
    op.create_check_constraint(
        "ck_member_status", "incident_group_members", "status IN ('SUGGESTED','CONFIRMED','REJECTED')"
    )
    # members of groups an officer already confirmed were confirmed with the group
    op.execute(
        "UPDATE incident_group_members m SET status = 'CONFIRMED' FROM incident_groups g "
        "WHERE g.id = m.group_id AND g.status = 'CONFIRMED'"
    )


def downgrade() -> None:
    op.drop_constraint("ck_member_status", "incident_group_members")
    op.drop_column("incident_group_members", "status")
