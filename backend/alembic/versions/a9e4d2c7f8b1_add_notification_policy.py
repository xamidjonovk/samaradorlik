"""add notification_policy

Revision ID: a9e4d2c7f8b1
Revises: f2b5c9d8a3e4
Create Date: 2026-04-20 13:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "a9e4d2c7f8b1"
down_revision: Union[str, None] = "f2b5c9d8a3e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_DEFAULT_EVENTS = [
    # (event_type, priority, ttl_seconds, android_channel_id, ios_level)
    ("task.assigned", "high", 86400, "tasks", "time_sensitive"),
    ("task.status_changed", "normal", 86400, "tasks", "active"),
    ("task.review", "high", 86400, "tasks", "time_sensitive"),
    ("task.overdue", "high", 86400, "deadlines", "time_sensitive"),
    ("task.deadline_48h", "normal", 86400, "deadlines", "active"),
    ("task.deadline_24h", "high", 86400, "deadlines", "time_sensitive"),
    ("blocker.created", "high", 86400, "blockers", "time_sensitive"),
    ("blocker.resolved", "normal", 86400, "blockers", "active"),
    ("deadline_request.submitted", "high", 86400, "approvals", "time_sensitive"),
    ("deadline_request.decided", "normal", 86400, "approvals", "active"),
    ("kpi.weekly", "low", 604800, "digests", "passive"),
    ("report.ready", "normal", 86400, "digests", "active"),
]


def upgrade() -> None:
    op.create_table(
        "notification_policy",
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "priority",
            sa.Enum("high", "normal", "low", name="pushpriority"),
            nullable=False,
            server_default="normal",
        ),
        sa.Column(
            "ttl_seconds",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("86400"),
        ),
        sa.Column("android_channel_id", sa.String(length=64), nullable=True),
        sa.Column(
            "ios_interruption_level",
            sa.Enum(
                "active",
                "passive",
                "time_sensitive",
                "critical",
                name="iosinterruptionlevel",
            ),
            nullable=False,
            server_default="active",
        ),
        sa.Column(
            "require_biometric_unlock",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("quiet_hours_start", sa.Integer(), nullable=True),
        sa.Column("quiet_hours_end", sa.Integer(), nullable=True),
        sa.Column(
            "quiet_hours_respect",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("event_type"),
    )

    # Seed defaults — raw SQL with enum casts (bulk_insert can't cast to enum)
    for ev, pr, ttl, ch, ios in _DEFAULT_EVENTS:
        op.execute(
            sa.text(
                "INSERT INTO notification_policy "
                "(event_type, priority, ttl_seconds, android_channel_id, ios_interruption_level) "
                "VALUES (:ev, CAST(:pr AS pushpriority), :ttl, :ch, "
                "CAST(:ios AS iosinterruptionlevel))"
            ).bindparams(ev=ev, pr=pr, ttl=ttl, ch=ch, ios=ios)
        )


def downgrade() -> None:
    op.drop_table("notification_policy")
    op.execute("DROP TYPE IF EXISTS pushpriority")
    op.execute("DROP TYPE IF EXISTS iosinterruptionlevel")
