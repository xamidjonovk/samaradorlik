"""add notification_send_log audit table

Revision ID: d1e8c2a4b6f7
Revises: b2f6e8a1c3d4
Create Date: 2026-04-27 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "d1e8c2a4b6f7"
down_revision: Union[str, None] = "b2f6e8a1c3d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "notification_send_log",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column(
            "source",
            sa.Enum(
                "manual", "system", "scheduled", name="notificationsendsource"
            ),
            nullable=False,
            server_default="system",
        ),
        sa.Column("sender_id", sa.UUID(), nullable=True),
        sa.Column("recipient_user_id", sa.UUID(), nullable=True),
        sa.Column(
            "recipient_count", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "success_count", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "failed_count", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "revoked_count", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "outcome",
            sa.Enum(
                "sent",
                "partial",
                "failed",
                "skipped",
                "no_devices",
                name="notificationsendoutcome",
            ),
            nullable=False,
        ),
        sa.Column("skip_reason", sa.String(length=64), nullable=True),
        sa.Column("delayed_seconds", sa.Integer(), nullable=True),
        sa.Column("error_summary", sa.String(length=512), nullable=True),
        sa.Column(
            "triggered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["sender_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["recipient_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_notification_send_log_event_type"),
        "notification_send_log",
        ["event_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_send_log_source"),
        "notification_send_log",
        ["source"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_send_log_sender_id"),
        "notification_send_log",
        ["sender_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_send_log_recipient_user_id"),
        "notification_send_log",
        ["recipient_user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_send_log_outcome"),
        "notification_send_log",
        ["outcome"],
        unique=False,
    )
    op.create_index(
        op.f("ix_notification_send_log_triggered_at"),
        "notification_send_log",
        ["triggered_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_notification_send_log_triggered_at"),
        table_name="notification_send_log",
    )
    op.drop_index(
        op.f("ix_notification_send_log_outcome"),
        table_name="notification_send_log",
    )
    op.drop_index(
        op.f("ix_notification_send_log_recipient_user_id"),
        table_name="notification_send_log",
    )
    op.drop_index(
        op.f("ix_notification_send_log_sender_id"),
        table_name="notification_send_log",
    )
    op.drop_index(
        op.f("ix_notification_send_log_source"),
        table_name="notification_send_log",
    )
    op.drop_index(
        op.f("ix_notification_send_log_event_type"),
        table_name="notification_send_log",
    )
    op.drop_table("notification_send_log")
    op.execute("DROP TYPE IF EXISTS notificationsendoutcome")
    op.execute("DROP TYPE IF EXISTS notificationsendsource")
