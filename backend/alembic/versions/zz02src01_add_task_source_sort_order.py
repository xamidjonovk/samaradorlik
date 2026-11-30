"""add sort_order to task_sources

Admin can drag task sources into a deliberate order; the dashboard source
table and the create-task dropdown both read that order instead of A-Z.
Existing rows are seeded by their current alphabetical position so the first
render after the migration looks exactly like the last render before it.

Revision ID: zz02src01
Revises: aq01vizrefresh01
Create Date: 2026-08-06
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "zz02src01"
down_revision: Union[str, None] = "aq01vizrefresh01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "task_sources",
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
    )
    # Seed with the alphabetical position that was implicit until now.
    op.execute(
        """
        UPDATE task_sources AS t
        SET sort_order = s.rn
        FROM (
            SELECT id, (row_number() OVER (ORDER BY name)) - 1 AS rn
            FROM task_sources
        ) AS s
        WHERE t.id = s.id
        """
    )


def downgrade() -> None:
    op.drop_column("task_sources", "sort_order")
