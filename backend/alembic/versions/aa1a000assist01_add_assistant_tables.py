"""add assistant submissions, files, drafts and draft events

AI topshiriq assistenti: the hokim's raw submission (voice / text / files) is
stored immutably, the AI draft derived from it is editable by reviewing staff,
and every state transition is appended to an audit log.

Purely additive — no existing table, column or migration is touched.

Revision ID: aa1a000assist01
Revises: z1a000form01
Create Date: 2026-07-31 02:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "aa1a000assist01"
down_revision: Union[str, None] = "z1a000form01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "assistant_submissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "creator_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column("modality", sa.String(length=16), nullable=False),
        sa.Column("text_input", sa.Text(), nullable=True),
        sa.Column("transcript", sa.Text(), nullable=True),
        sa.Column("audio_key", sa.String(length=512), nullable=True),
        sa.Column("audio_mime", sa.String(length=128), nullable=True),
        sa.Column("audio_bytes", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="new"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_assistant_submissions_creator_id", "assistant_submissions", ["creator_id"]
    )
    op.create_index(
        "ix_assistant_submissions_status", "assistant_submissions", ["status"]
    )
    op.create_index(
        "ix_assistant_submissions_created_at", "assistant_submissions", ["created_at"]
    )

    op.create_table(
        "assistant_submission_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "submission_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("assistant_submissions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("filename", sa.String(length=512), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_assistant_submission_files_submission_id",
        "assistant_submission_files",
        ["submission_id"],
    )

    op.create_table(
        "assistant_drafts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "submission_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("assistant_submissions.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("title", sa.String(length=500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("suggested_assignee_ids", postgresql.JSONB(), nullable=True),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("priority", sa.String(length=20), nullable=False, server_default="medium"),
        sa.Column("state", sa.String(length=16), nullable=False, server_default="new"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("ai_fields", postgresql.JSONB(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "reviewed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "routed_task_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tasks.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
    op.create_index("ix_assistant_drafts_state", "assistant_drafts", ["state"])
    op.create_index(
        "ix_assistant_drafts_submission_id", "assistant_drafts", ["submission_id"]
    )

    op.create_table(
        "assistant_draft_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "draft_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("assistant_drafts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "actor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("from_state", sa.String(length=16), nullable=True),
        sa.Column("to_state", sa.String(length=16), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_assistant_draft_events_draft_id", "assistant_draft_events", ["draft_id"]
    )


def downgrade() -> None:
    op.drop_table("assistant_draft_events")
    op.drop_table("assistant_drafts")
    op.drop_table("assistant_submission_files")
    op.drop_table("assistant_submissions")
