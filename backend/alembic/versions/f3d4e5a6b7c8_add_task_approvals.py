"""add task_approvals (multi-level approval chain per TASK_FLOW.md §9)

Revision ID: f3d4e5a6b7c8
Revises: f2c3d4e5a6b7
Create Date: 2026-04-30 11:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "f3d4e5a6b7c8"
down_revision: Union[str, None] = "f2c3d4e5a6b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "task_approvals",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=False),
        sa.Column("approver_id", sa.UUID(), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.Column("round", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "decision",
            sa.Enum("pending", "approved", "rejected", "stale", name="taskapprovaldecision"),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["approver_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "round", "level", name="uq_task_approval_round_level"),
    )
    op.create_index(
        op.f("ix_task_approvals_task_id"), "task_approvals", ["task_id"], unique=False
    )
    op.create_index(
        op.f("ix_task_approvals_approver_id"),
        "task_approvals",
        ["approver_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_task_approvals_approver_id"), table_name="task_approvals")
    op.drop_index(op.f("ix_task_approvals_task_id"), table_name="task_approvals")
    op.drop_table("task_approvals")
    op.execute("DROP TYPE IF EXISTS taskapprovaldecision")
