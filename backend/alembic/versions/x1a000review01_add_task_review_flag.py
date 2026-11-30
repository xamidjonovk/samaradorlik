"""add task review flag (needs_review + review_reason)

Task-flow review gate: creation paths that assign users outside the assigner's
TaskFlowRule now create the task with the allowed subset and flag it for a
REVIEWER to resolve, instead of hard-rejecting the whole request.

Revision ID: x1a000review01
Revises: w2a000init02
"""
from typing import Union

import sqlalchemy as sa

from alembic import op

revision: str = "x1a000review01"
down_revision: Union[str, tuple, None] = "w2a000init02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tasks",
        sa.Column(
            "needs_review",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "tasks",
        sa.Column("review_reason", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tasks", "review_reason")
    op.drop_column("tasks", "needs_review")
