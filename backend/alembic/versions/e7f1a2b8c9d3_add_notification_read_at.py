"""add read_at to notifications

Revision ID: e7f1a2b8c9d3
Revises: c8b2a7e5f3d9
Create Date: 2026-04-22 14:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e7f1a2b8c9d3"
down_revision: Union[str, None] = "c8b2a7e5f3d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "notifications",
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
    )
    # Backfill: for existing is_read=True rows, set read_at = created_at.
    op.execute(
        "UPDATE notifications SET read_at = created_at WHERE is_read = true AND read_at IS NULL"
    )


def downgrade() -> None:
    op.drop_column("notifications", "read_at")
