"""add audio_transcripts.flags and action_density

Revision ID: h2i3j4k5l6m7
Revises: g1h2i3j4k5l6
Create Date: 2026-05-18 00:00:00.000000

Projects: projects-q8ro

Adds two columns to audio_transcripts:
  flags         JSONB nullable — list of sentiment/urgency flag dicts
                {type, summary, segment_start_ms, segment_end_ms}
                types: "urgent", "blocked", "conflict"
  action_density FLOAT nullable — 0.0–1.0 ratio of task-dense utterances
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "h2i3j4k5l6m7"
down_revision = "g1h2i3j4k5l6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "audio_transcripts",
        sa.Column("flags", JSONB, nullable=True),
    )
    op.add_column(
        "audio_transcripts",
        sa.Column("action_density", sa.Float, nullable=True),
    )


def downgrade() -> None:
    op.drop_column("audio_transcripts", "action_density")
    op.drop_column("audio_transcripts", "flags")
