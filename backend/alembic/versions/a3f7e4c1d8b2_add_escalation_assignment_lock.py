"""add escalation: user assignment_locked + TASK_ESCALATED / TASK_REASSIGNMENT_LOCKED notif types

Revision ID: a3f7e4c1d8b2
Revises: d2f6a4c1b9e3
Create Date: 2026-04-30 00:00:00.000000

TASK_FLOW.md §10 — Escalation engine. Adds:
  * `users.assignment_locked` (+ locked_at, locked_reason) so the assignment
    pre-flight check in tasks.api can reject locked users without a join.
  * Two notification enum values for the new fan-out events. Existing
    NotificationType enum binding stores the *member name*, so values are
    upper-case (matches REPORT_READY / MANUAL_BROADCAST precedent).
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "a3f7e4c1d8b2"
down_revision: Union[str, None] = "d2f6a4c1b9e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "assignment_locked",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "users",
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("locked_reason", sa.Text(), nullable=True),
    )

    op.execute("ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'TASK_ESCALATED'")
    op.execute(
        "ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'TASK_REASSIGNMENT_LOCKED'"
    )


def downgrade() -> None:
    op.drop_column("users", "locked_reason")
    op.drop_column("users", "locked_at")
    op.drop_column("users", "assignment_locked")
    # Postgres cannot drop individual enum values. Harmless to leave.
