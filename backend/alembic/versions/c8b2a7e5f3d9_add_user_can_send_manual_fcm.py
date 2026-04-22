"""add can_send_manual_fcm to users

Revision ID: c8b2a7e5f3d9
Revises: f2b5c9d8a3e4
Create Date: 2026-04-22 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c8b2a7e5f3d9"
down_revision: Union[str, None] = "b3c7d2e8f4a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "can_send_manual_fcm",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "can_send_manual_fcm")
