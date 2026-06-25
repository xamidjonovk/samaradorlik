"""add task_recurrences

Revision ID: c2e7a9d4f6b3
Revises: b9d1c5a4e2f1
Create Date: 2026-04-19 14:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c2e7a9d4f6b3"
down_revision: Union[str, None] = "b9d1c5a4e2f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "task_recurrences",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("cron_expr", sa.String(length=120), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("template_task_id", sa.UUID(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("deadline_offset_hours", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["template_task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_task_recurrences_template_task_id"),
        "task_recurrences",
        ["template_task_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_task_recurrences_created_by"),
        "task_recurrences",
        ["created_by"],
        unique=False,
    )
    op.create_index(
        op.f("ix_task_recurrences_active"), "task_recurrences", ["active"], unique=False
    )
    op.create_index(
        op.f("ix_task_recurrences_next_run_at"),
        "task_recurrences",
        ["next_run_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_task_recurrences_next_run_at"), table_name="task_recurrences")
    op.drop_index(op.f("ix_task_recurrences_active"), table_name="task_recurrences")
    op.drop_index(op.f("ix_task_recurrences_created_by"), table_name="task_recurrences")
    op.drop_index(op.f("ix_task_recurrences_template_task_id"), table_name="task_recurrences")
    op.drop_table("task_recurrences")
