"""One complaint, several departments: a part ticket points to its main ticket.

Additive only (plan rule 4): one nullable column + index + foreign key; existing rows are unchanged.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-26
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("grievances", sa.Column("parent_grievance_id", sa.String(length=20), nullable=True))
    op.create_index(op.f("ix_grievances_parent_grievance_id"), "grievances", ["parent_grievance_id"])
    op.create_foreign_key("fk_grievances_parent_grievance_id_grievances", "grievances", "grievances",
                          ["parent_grievance_id"], ["grievance_id"])


def downgrade() -> None:
    op.drop_constraint("fk_grievances_parent_grievance_id_grievances", "grievances", type_="foreignkey")
    op.drop_index(op.f("ix_grievances_parent_grievance_id"), table_name="grievances")
    op.drop_column("grievances", "parent_grievance_id")
