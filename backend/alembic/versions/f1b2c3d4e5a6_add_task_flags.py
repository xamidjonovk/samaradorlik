"""add task_flags table (sub-state flags per TASK_FLOW.md §2.2)

Revision ID: f1b2c3d4e5a6
Revises: a1c4e7b9f2d3
Create Date: 2026-04-30 09:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "f1b2c3d4e5a6"
down_revision: Union[str, None] = "a1c4e7b9f2d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "task_flags",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=False),
        sa.Column(
            "flag_type",
            sa.Enum("delayed", "blocked", "escalated", name="taskflagtype"),
            nullable=False,
        ),
        sa.Column(
            "set_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("set_by", sa.UUID(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", sa.UUID(), nullable=True),
        sa.Column("metadata", sa.dialects.postgresql.JSONB(), nullable=True),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["set_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_task_flags_task_id"), "task_flags", ["task_id"], unique=False
    )
    op.create_index(
        op.f("ix_task_flags_flag_type"), "task_flags", ["flag_type"], unique=False
    )
    # One active flag per (task, type). Partial unique index — historical rows
    # with resolved_at set are exempt.
    op.create_index(
        "uq_task_flags_active",
        "task_flags",
        ["task_id", "flag_type"],
        unique=True,
        postgresql_where=sa.text("resolved_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_task_flags_active", table_name="task_flags")
    op.drop_index(op.f("ix_task_flags_flag_type"), table_name="task_flags")
    op.drop_index(op.f("ix_task_flags_task_id"), table_name="task_flags")
    op.drop_table("task_flags")
    op.execute("DROP TYPE IF EXISTS taskflagtype")
