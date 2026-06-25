"""add executor_removal_requests (TASK_FLOW.md §8)

Revision ID: d2f6a4c1b9e3
Revises: c5e9b3a8d6f1
Create Date: 2026-04-30 16:00:00.000000

Executor cannot reject directly — files a removal request, creator decides.
Partial unique index enforces one PENDING per (task, executor).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "d2f6a4c1b9e3"
down_revision: Union[str, None] = "c5e9b3a8d6f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "executor_removal_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("executor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending", "approved", "rejected", "cancelled",
                name="executorremovalrequeststatus",
            ),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("decided_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["executor_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["decided_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_executor_removal_requests_task_id"),
        "executor_removal_requests",
        ["task_id"],
    )
    op.create_index(
        op.f("ix_executor_removal_requests_executor_id"),
        "executor_removal_requests",
        ["executor_id"],
    )
    op.create_index(
        op.f("ix_executor_removal_requests_status"),
        "executor_removal_requests",
        ["status"],
    )
    # At most one PENDING per (task, executor); APPROVED/REJECTED/CANCELLED rows
    # may stack as historical record.
    op.execute(
        "CREATE UNIQUE INDEX uq_executor_removal_one_pending "
        "ON executor_removal_requests (task_id, executor_id) "
        "WHERE status = 'pending'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_executor_removal_one_pending")
    op.drop_index(
        op.f("ix_executor_removal_requests_status"),
        table_name="executor_removal_requests",
    )
    op.drop_index(
        op.f("ix_executor_removal_requests_executor_id"),
        table_name="executor_removal_requests",
    )
    op.drop_index(
        op.f("ix_executor_removal_requests_task_id"),
        table_name="executor_removal_requests",
    )
    op.drop_table("executor_removal_requests")
    op.execute("DROP TYPE IF EXISTS executorremovalrequeststatus")
