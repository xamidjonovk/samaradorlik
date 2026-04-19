"""add deadline_change_requests

Revision ID: a8c3f1e2b4d5
Revises: 3f582b766837
Create Date: 2026-04-19 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "a8c3f1e2b4d5"
down_revision: Union[str, None] = "3f582b766837"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_NEW_NOTIF_TYPES = (
    "DEADLINE_REQUEST_CREATED",
    "DEADLINE_REQUEST_APPROVED",
    "DEADLINE_REQUEST_REJECTED",
)


def upgrade() -> None:
    # Append new notification type enum values. Postgres 12+ allows ADD VALUE inside
    # a transaction; IF NOT EXISTS keeps this migration idempotent.
    for value in _NEW_NOTIF_TYPES:
        op.execute(
            f"ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS '{value}'"
        )

    op.create_table(
        "deadline_change_requests",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=False),
        sa.Column("proposer_id", sa.UUID(), nullable=False),
        sa.Column("approver_id", sa.UUID(), nullable=True),
        sa.Column("old_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("new_deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("PENDING", "APPROVED", "REJECTED", name="deadlinerequeststatus"),
            nullable=False,
        ),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["proposer_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["approver_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_deadline_change_requests_task_id"),
        "deadline_change_requests",
        ["task_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_deadline_change_requests_status"),
        "deadline_change_requests",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_deadline_change_requests_status"),
        table_name="deadline_change_requests",
    )
    op.drop_index(
        op.f("ix_deadline_change_requests_task_id"),
        table_name="deadline_change_requests",
    )
    op.drop_table("deadline_change_requests")
    op.execute("DROP TYPE IF EXISTS deadlinerequeststatus")
    # Note: Postgres does not support dropping individual enum values, so the
    # three DEADLINE_REQUEST_* values added above remain on the notificationtype
    # enum after downgrade. Harmless — nothing references them once the table is
    # gone.
