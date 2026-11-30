"""add MANUAL_BROADCAST notification type

Revision ID: b2f6e8a1c3d4
Revises: a4e9c8d3f5b2
Create Date: 2026-04-23 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "b2f6e8a1c3d4"
down_revision: Union[str, None] = "a4e9c8d3f5b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'MANUAL_BROADCAST'")


def downgrade() -> None:
    # Postgres cannot drop individual enum values. Harmless to leave.
    pass
