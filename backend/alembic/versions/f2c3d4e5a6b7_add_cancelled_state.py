"""add CANCELLED task state + cancellation columns + TASK_CANCELLED notif type

Revision ID: f2c3d4e5a6b7
Revises: f1b2c3d4e5a6
Create Date: 2026-04-30 10:00:00.000000

TASK_FLOW.md §4 + §12: cancellation by Rahbar / Bo'lim boshlig'i.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "f2c3d4e5a6b7"
down_revision: Union[str, None] = "f1b2c3d4e5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE taskstatus ADD VALUE IF NOT EXISTS 'CANCELLED'")
    op.execute("ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'TASK_CANCELLED'")

    op.add_column("tasks", sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("tasks", sa.Column("cancelled_by", sa.UUID(), nullable=True))
    op.add_column("tasks", sa.Column("cancellation_reason", sa.Text(), nullable=True))
    op.create_foreign_key(
        "fk_tasks_cancelled_by_users",
        "tasks",
        "users",
        ["cancelled_by"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_tasks_cancelled_by_users", "tasks", type_="foreignkey")
    op.drop_column("tasks", "cancellation_reason")
    op.drop_column("tasks", "cancelled_by")
    op.drop_column("tasks", "cancelled_at")
    # Postgres cannot drop individual enum values. Harmless to leave.
