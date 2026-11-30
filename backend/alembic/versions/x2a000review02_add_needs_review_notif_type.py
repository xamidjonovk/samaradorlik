"""add TASK_NEEDS_REVIEW notification type

Task-flow review gate emits a task_needs_review notification to the creator and
scoped REVIEWERs when a creation path assigns only the allowed subset. The
notifications.type column is a Postgres enum, so the value must be added to the
type before any such row is inserted.

Revision ID: x2a000review02
Revises: x1a000review01
"""
from typing import Sequence, Union

from alembic import op

revision: str = "x2a000review02"
down_revision: Union[str, None] = "x1a000review01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'TASK_NEEDS_REVIEW'"
    )


def downgrade() -> None:
    # Postgres cannot drop individual enum values. Harmless to leave.
    pass
