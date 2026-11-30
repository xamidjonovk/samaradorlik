"""add dashboard ticket sort order

Revision ID: at02dashsort
Revises: at01telegramcount
Create Date: 2026-08-07
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "at02dashsort"
down_revision: Union[str, None] = "at01telegramcount"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "dashboard_items",
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("dashboard_items", "sort_order")
