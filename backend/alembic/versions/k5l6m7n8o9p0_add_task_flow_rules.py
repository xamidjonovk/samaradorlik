"""add task_flow_rules

projects-o9i1: admin-configurable assignment-flow rules. Gates who an assigner
may put on a task's assignee list (department-head scoping, level band, creator
exclusion). Reuses the existing Postgres ``role`` enum for scope_role.

Revision ID: k5l6m7n8o9p0
Revises: j4k5l6m7n8o9
Create Date: 2026-06-22

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "k5l6m7n8o9p0"
down_revision: Union[str, None] = "j4k5l6m7n8o9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Reference the existing enum type without re-creating it.
    role_enum = postgresql.ENUM(name="role", create_type=False)

    op.create_table(
        "task_flow_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("scope_role", role_enum, nullable=True),
        sa.Column(
            "scope_department_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("departments.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("min_level", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("max_level", sa.Integer(), nullable=False, server_default="9"),
        sa.Column("allow_cross_dept", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("allow_assign_creator", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_task_flow_rules_scope_role", "task_flow_rules", ["scope_role"])
    op.create_index(
        "ix_task_flow_rules_scope_department_id", "task_flow_rules", ["scope_department_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_task_flow_rules_scope_department_id", table_name="task_flow_rules")
    op.drop_index("ix_task_flow_rules_scope_role", table_name="task_flow_rules")
    op.drop_table("task_flow_rules")
