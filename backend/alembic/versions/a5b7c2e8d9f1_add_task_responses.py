"""add task_responses + task_files.response_id

Revision ID: a5b7c2e8d9f1
Revises: c4a7f2b8e6d1
Create Date: 2026-05-02 10:00:00.000000

projects-q7t9.1: decouple work-context from the IN_REVIEW status transition.
Introduces task_responses (executor's work submission while in_progress: optional
comment + linked files). task_files.response_id is the optional grouping FK —
files uploaded standalone keep response_id NULL.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "a5b7c2e8d9f1"
down_revision: Union[str, None] = "c4a7f2b8e6d1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "task_responses",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column(
            "task_id", sa.UUID(),
            sa.ForeignKey("tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "author_id", sa.UUID(),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_task_responses_task_id", "task_responses", ["task_id"])

    op.add_column(
        "task_files",
        sa.Column(
            "response_id", sa.UUID(),
            sa.ForeignKey("task_responses.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_task_files_response_id", "task_files", ["response_id"])


def downgrade() -> None:
    op.drop_index("ix_task_files_response_id", table_name="task_files")
    op.drop_column("task_files", "response_id")
    op.drop_index("ix_task_responses_task_id", table_name="task_responses")
    op.drop_table("task_responses")
