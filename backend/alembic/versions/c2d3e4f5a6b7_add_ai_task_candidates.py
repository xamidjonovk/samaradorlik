"""add ai_task_candidates table (projects-bhvq)

Revision ID: c2d3e4f5a6b7
Revises: b1c2d3e4f5a6
Create Date: 2026-05-07 14:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "c2d3e4f5a6b7"
down_revision: Union[str, None] = "b1c2d3e4f5a6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create enum type idempotently
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'aitaskcandidatestatus') THEN
                CREATE TYPE aitaskcandidatestatus AS ENUM (
                    'pending_review',
                    'approved',
                    'rejected'
                );
            END IF;
        END$$;
        """
    )

    op.create_table(
        "ai_task_candidates",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=True),
        sa.Column("transcript_id", sa.UUID(), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("assignee_role", sa.String(255), nullable=True),
        sa.Column("deadline_raw", sa.String(100), nullable=True),
        sa.Column("priority", sa.String(20), nullable=False, server_default="medium"),
        sa.Column(
            "status",
            postgresql.ENUM(
                "pending_review", "approved", "rejected",
                name="aitaskcandidatestatus",
                create_type=False,
            ),
            nullable=False,
            server_default="pending_review",
        ),
        sa.Column("reviewed_by", sa.UUID(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("task_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["audio_sessions.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["transcript_id"],
            ["audio_transcripts.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["task_id"],
            ["tasks.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_task_candidates_session_id", "ai_task_candidates", ["session_id"])
    op.create_index("ix_ai_task_candidates_transcript_id", "ai_task_candidates", ["transcript_id"])
    op.create_index("ix_ai_task_candidates_created_by", "ai_task_candidates", ["created_by"])
    op.create_index("ix_ai_task_candidates_status", "ai_task_candidates", ["status"])
    op.create_index("ix_ai_task_candidates_task_id", "ai_task_candidates", ["task_id"])


def downgrade() -> None:
    op.drop_index("ix_ai_task_candidates_task_id", table_name="ai_task_candidates")
    op.drop_index("ix_ai_task_candidates_status", table_name="ai_task_candidates")
    op.drop_index("ix_ai_task_candidates_created_by", table_name="ai_task_candidates")
    op.drop_index("ix_ai_task_candidates_transcript_id", table_name="ai_task_candidates")
    op.drop_index("ix_ai_task_candidates_session_id", table_name="ai_task_candidates")
    op.drop_table("ai_task_candidates")
    op.execute("DROP TYPE IF EXISTS aitaskcandidatestatus")
