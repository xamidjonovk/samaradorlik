"""add word_timestamps JSONB column to audio_transcripts (projects-asmk)

Additive/nullable — older rows work with NULL (segment-level highlighting fallback).

Revision ID: d1a2b3c4e5f6
Revises: c2d3e4f5a6b7
Create Date: 2026-05-07 18:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "d1a2b3c4e5f6"
down_revision: Union[str, None] = "c2d3e4f5a6b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Nullable JSONB — older rows keep NULL; playback UI falls back to
    # segment-level highlighting when this column is absent/NULL.
    op.add_column(
        "audio_transcripts",
        sa.Column(
            "word_timestamps",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )
    # Also add chunk_sequence to correlate transcript back to its audio chunk
    # (needed for byte-offset audio seeking)
    op.add_column(
        "audio_transcripts",
        sa.Column("chunk_sequence", sa.Integer(), nullable=True),
    )
    # start_time / end_time in seconds relative to session start — segment level
    op.add_column(
        "audio_transcripts",
        sa.Column("start_time", sa.Float(), nullable=True),
    )
    op.add_column(
        "audio_transcripts",
        sa.Column("end_time", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("audio_transcripts", "end_time")
    op.drop_column("audio_transcripts", "start_time")
    op.drop_column("audio_transcripts", "chunk_sequence")
    op.drop_column("audio_transcripts", "word_timestamps")
