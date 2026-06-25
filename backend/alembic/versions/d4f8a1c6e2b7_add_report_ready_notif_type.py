"""add REPORT_READY notification type

Revision ID: d4f8a1c6e2b7
Revises: c2e7a9d4f6b3
Create Date: 2026-04-19 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "d4f8a1c6e2b7"
down_revision: Union[str, None] = "c2e7a9d4f6b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'REPORT_READY'")


def downgrade() -> None:
    # Postgres cannot drop individual enum values. Harmless to leave.
    pass
