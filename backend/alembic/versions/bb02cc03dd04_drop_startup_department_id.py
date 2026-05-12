"""drop department_id from startups table (startups are global flat list)

Revision ID: bb02cc03dd04
Revises: aa01bb02cc03
Create Date: 2026-05-12 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "bb02cc03dd04"
down_revision: Union[str, tuple, None] = "aa01bb02cc03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop FK constraint first, then the index, then the column
    op.drop_constraint(
        "startups_department_id_fkey",
        "startups",
        type_="foreignkey",
    )
    op.drop_index("ix_startups_department_id", table_name="startups")
    op.drop_column("startups", "department_id")


def downgrade() -> None:
    op.add_column(
        "startups",
        sa.Column(
            "department_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_startups_department_id",
        "startups",
        ["department_id"],
        unique=False,
    )
    op.create_foreign_key(
        "startups_department_id_fkey",
        "startups",
        "departments",
        ["department_id"],
        ["id"],
        ondelete="SET NULL",
    )
