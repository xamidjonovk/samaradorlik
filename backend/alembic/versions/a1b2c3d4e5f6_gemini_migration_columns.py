"""gemini migration columns

Revision ID: a1b2c3d4e5f6
Revises: ff06aa07bb08
Create Date: 2026-05-12 00:00:00.000000

Adds all new columns required for the Gemini batch STT migration:

audio_transcripts:
  - utterances      JSONB nullable
  - gemini_file_uri VARCHAR(512) nullable
  - model_name      VARCHAR(64) nullable

ai_task_candidates:
  - segment_start_ms      INTEGER nullable
  - segment_end_ms        INTEGER nullable
  - assignee_name_hint    VARCHAR(255) nullable
  - suggested_assignee_id UUID nullable FK users(id) ON DELETE SET NULL

audio_sessions:
  - last_heartbeat_at       TIMESTAMPTZ nullable
  - heartbeat_grace_seconds INTEGER NOT NULL DEFAULT 120

role enum:
  - 'reviewer' value added (IF NOT EXISTS)

Legacy columns (word_timestamps, chunk_sequence, start_time, end_time) are
intentionally kept nullable for one release cycle — dropped in the phase-3
cleanup migration (projects-ma43).
"""
from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op

# revision identifiers, used by Alembic.
revision = "a1b2c3d4e5f6"
down_revision = "ff06aa07bb08"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -----------------------------------------------------------------------
    # 1. Add 'reviewer' to the role enum
    #    ALTER TYPE must run outside a transaction in Postgres.
    # -----------------------------------------------------------------------
    op.execute("ALTER TYPE role ADD VALUE IF NOT EXISTS 'reviewer'")

    # -----------------------------------------------------------------------
    # 2. audio_transcripts — new Gemini columns
    # -----------------------------------------------------------------------
    op.add_column(
        "audio_transcripts",
        sa.Column("utterances", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "audio_transcripts",
        sa.Column("gemini_file_uri", sa.String(512), nullable=True),
    )
    op.add_column(
        "audio_transcripts",
        sa.Column("model_name", sa.String(64), nullable=True),
    )

    # -----------------------------------------------------------------------
    # 3. ai_task_candidates — audio-anchor + assignee columns
    # -----------------------------------------------------------------------
    op.add_column(
        "ai_task_candidates",
        sa.Column("segment_start_ms", sa.Integer(), nullable=True),
    )
    op.add_column(
        "ai_task_candidates",
        sa.Column("segment_end_ms", sa.Integer(), nullable=True),
    )
    op.add_column(
        "ai_task_candidates",
        sa.Column("assignee_name_hint", sa.String(255), nullable=True),
    )
    op.add_column(
        "ai_task_candidates",
        sa.Column(
            "suggested_assignee_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_ai_task_candidates_suggested_assignee_id",
        "ai_task_candidates",
        ["suggested_assignee_id"],
    )

    # -----------------------------------------------------------------------
    # 4. audio_sessions — WS heartbeat state
    # -----------------------------------------------------------------------
    op.add_column(
        "audio_sessions",
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "audio_sessions",
        sa.Column(
            "heartbeat_grace_seconds",
            sa.Integer(),
            nullable=False,
            server_default="120",
        ),
    )


def downgrade() -> None:
    # audio_sessions
    op.drop_column("audio_sessions", "heartbeat_grace_seconds")
    op.drop_column("audio_sessions", "last_heartbeat_at")

    # ai_task_candidates
    op.drop_index(
        "ix_ai_task_candidates_suggested_assignee_id",
        table_name="ai_task_candidates",
    )
    op.drop_column("ai_task_candidates", "suggested_assignee_id")
    op.drop_column("ai_task_candidates", "assignee_name_hint")
    op.drop_column("ai_task_candidates", "segment_end_ms")
    op.drop_column("ai_task_candidates", "segment_start_ms")

    # audio_transcripts
    op.drop_column("audio_transcripts", "model_name")
    op.drop_column("audio_transcripts", "gemini_file_uri")
    op.drop_column("audio_transcripts", "utterances")

    # Note: Postgres does not support removing enum values.
    # 'reviewer' stays in the role enum on downgrade.
