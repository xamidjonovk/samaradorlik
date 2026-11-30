"""add task_comments.edited_at

projects-lpsi: comments are no longer strictly append-only — the author can
edit/delete within a short window. `edited_at` distinguishes a touched
comment from a fresh one in the UI; null = never edited.

Revision ID: c1d2e3f4a5b6
Revises: b7e3f1c9a4d2
Create Date: 2026-05-03 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c1d2e3f4a5b6"
down_revision: Union[str, None] = "b7e3f1c9a4d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "task_comments",
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("task_comments", "edited_at")
