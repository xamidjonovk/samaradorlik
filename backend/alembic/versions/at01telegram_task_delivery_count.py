"""add task Telegram delivery counter

Revision ID: at01telegramcount
Revises: zz02src01
Create Date: 2026-08-07
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "at01telegramcount"
down_revision: Union[str, None] = "zz02src01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tasks",
        sa.Column("telegram_delivery_count", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("tasks", "telegram_delivery_count")
