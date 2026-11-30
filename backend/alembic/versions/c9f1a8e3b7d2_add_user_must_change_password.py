"""add must_change_password to users

Revision ID: c9f1a8e3b7d2
Revises: b6c4d2e9a1f7
Create Date: 2026-04-30 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c9f1a8e3b7d2"
down_revision: Union[str, None] = "b6c4d2e9a1f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "must_change_password")
