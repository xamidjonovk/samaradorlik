"""add TASK_RESPONSE_CREATED notification type + policy seed (projects-xldl)

Revision ID: b7e3f1c9a4d2
Revises: a5b7c2e8d9f1
Create Date: 2026-05-03 12:00:00.000000

Adds the TASK_RESPONSE_CREATED notificationtype enum value used by the
chain-creator fan-out emitted from POST /tasks/{id}/responses, and seeds
the matching admin push policy so device delivery follows the same shape
as the other task-domain events.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b7e3f1c9a4d2"
down_revision: Union[str, None] = "a5b7c2e8d9f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'TASK_RESPONSE_CREATED'"
    )
    op.execute(
        sa.text(
            "INSERT INTO notification_policy "
            "(event_type, priority, ttl_seconds, android_channel_id, ios_interruption_level) "
            "VALUES (:ev, CAST(:pr AS pushpriority), :ttl, :ch, "
            "CAST(:ios AS iosinterruptionlevel)) "
            "ON CONFLICT (event_type) DO NOTHING"
        ).bindparams(
            ev="task.response_created",
            pr="normal",
            ttl=86400,
            ch="tasks",
            ios="active",
        )
    )


def downgrade() -> None:
    op.execute(
        "DELETE FROM notification_policy WHERE event_type = 'task.response_created'"
    )
