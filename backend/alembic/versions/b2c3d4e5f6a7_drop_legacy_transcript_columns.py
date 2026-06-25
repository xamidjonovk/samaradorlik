"""drop legacy transcript columns

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-05-12 00:00:00.000000

Phase-3 cleanup (projects-ma43): drop columns from audio_transcripts that
were superseded by the Gemini batch STT migration (utterances JSONB).

Dropped columns:
  audio_transcripts:
    - word_timestamps   (JSONB — per-word timing from Whisper, replaced by utterances)
    - chunk_sequence    (INTEGER — which 2 s chunk this partial came from)
    - start_time        (FLOAT — offset seconds within chunk)
    - end_time          (FLOAT — offset seconds within chunk)

NOTE: `is_final` is intentionally kept — it still serves as an idempotency
guard in the finalize worker and the list-sessions has_transcript subquery.

Pre-flight assertion: verify no application code references the dropped columns
before applying this migration.
"""
from __future__ import annotations

from alembic import op


# revision identifiers, used by Alembic.
revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
# These legacy columns are ADDED by d1a2b3c4e5f6 on a parallel branch. Without
# this cross-branch dependency Alembic may schedule this drop before that add,
# so replaying from base fails with UndefinedColumn. (Pre-existing chain bug.)
depends_on = "d1a2b3c4e5f6"


def upgrade() -> None:
    op.drop_column("audio_transcripts", "word_timestamps")
    op.drop_column("audio_transcripts", "chunk_sequence")
    op.drop_column("audio_transcripts", "start_time")
    op.drop_column("audio_transcripts", "end_time")


def downgrade() -> None:
    import sqlalchemy as sa
    from sqlalchemy.dialects import postgresql

    op.add_column(
        "audio_transcripts",
        sa.Column("end_time", sa.Float(), nullable=True),
    )
    op.add_column(
        "audio_transcripts",
        sa.Column("start_time", sa.Float(), nullable=True),
    )
    op.add_column(
        "audio_transcripts",
        sa.Column("chunk_sequence", sa.Integer(), nullable=True),
    )
    op.add_column(
        "audio_transcripts",
        sa.Column(
            "word_timestamps",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )
