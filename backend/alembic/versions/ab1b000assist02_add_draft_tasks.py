"""add assistant draft tasks — one submission may yield several tasks

A single recording can contain instructions for several executors. The AI
already returns a LIST (`_RESPONSE_SCHEMA.tasks`); until now only `tasks[0]`
survived. This child table stores every extracted task as its own editable,
independently routable row.

Purely additive:

* `assistant_drafts` keeps every column it has, including the single-task
  fields — they stay populated with the first task so any existing consumer
  (mobile, an open browser tab, the old `/route` endpoint) keeps working.
* the `submission_id` UNIQUE constraint on `assistant_drafts` is untouched:
  one submission still has exactly one draft *group*; the group now holds N
  task rows.
* deletion is soft (`deleted_at`) — this is a government audit trail, and the
  original submission behind it is never touched.

Revision ID: ab1b000assist02
Revises: aa1a000assist01
Create Date: 2026-07-31 09:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "ab1b000assist02"
down_revision: Union[str, None] = "aa1a000assist01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "assistant_draft_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "draft_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("assistant_drafts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Display order inside the group — the order the AI listed them in.
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("title", sa.String(length=500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("assignee_ids", postgresql.JSONB(), nullable=True),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("priority", sa.String(length=20), nullable=False, server_default="medium"),
        # editing | routed | deleted
        sa.Column("state", sa.String(length=16), nullable=False, server_default="editing"),
        # The AI's own extraction for this row, kept for the "AI aniqladi" marker.
        sa.Column("ai_fields", postgresql.JSONB(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "routed_task_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tasks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "reviewed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_assistant_draft_tasks_draft_id", "assistant_draft_tasks", ["draft_id"]
    )
    # Drives the sidebar badge: count of rows still awaiting routing.
    op.create_index(
        "ix_assistant_draft_tasks_state", "assistant_draft_tasks", ["state"]
    )


def downgrade() -> None:
    # Only the table this migration created. Nothing else is dropped.
    op.drop_index("ix_assistant_draft_tasks_state", table_name="assistant_draft_tasks")
    op.drop_index("ix_assistant_draft_tasks_draft_id", table_name="assistant_draft_tasks")
    op.drop_table("assistant_draft_tasks")
