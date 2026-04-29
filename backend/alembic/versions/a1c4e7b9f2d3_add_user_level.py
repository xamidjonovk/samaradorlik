"""add user level column

Revision ID: a1c4e7b9f2d3
Revises: d1e8c2a4b6f7
Create Date: 2026-04-29 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "a1c4e7b9f2d3"
down_revision: Union[str, None] = "d1e8c2a4b6f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "level",
            sa.Integer(),
            nullable=False,
            server_default="9",
        ),
    )
    op.create_check_constraint(
        "ck_users_level_range",
        "users",
        "level >= 1 AND level <= 9",
    )


def downgrade() -> None:
    op.drop_constraint("ck_users_level_range", "users", type_="check")
    op.drop_column("users", "level")
