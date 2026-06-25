"""add TASK_FLOW notification types — bys

Revision ID: b6c4d2e9a1f7
Revises: a3f7e4c1d8b2
Create Date: 2026-04-30 12:00:00.000000

TASK_FLOW.md §6 §7 §9 §10 §11 — distinct enum members so per-event
NotificationPreference + UserNotificationPrefs gating is meaningful
(reusing TASK_STATUS_CHANGED for approval+cascade events lumped them
under one toggle and broke spec gating).
"""
from typing import Sequence, Union

from alembic import op


revision: str = "b6c4d2e9a1f7"
down_revision: Union[str, None] = "a3f7e4c1d8b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_NEW_VALUES = (
    "APPROVAL_REJECTED",
    "APPROVAL_LEVEL_DECIDED",
    "DEPENDENT_CANCELLED",
    "AUTO_BLOCKER",
)


def upgrade() -> None:
    for v in _NEW_VALUES:
        op.execute(f"ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS '{v}'")


def downgrade() -> None:
    # Postgres cannot drop individual enum values. Harmless to leave.
    pass
