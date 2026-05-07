"""add (session_id, sequence) unique constraint on audio_chunks for idempotent retries

Without this, a transient 503 (Kafka produce failure) followed by a client
retry creates a duplicate audio_chunks row + duplicate MinIO object + duplicate
Kafka message → STT runs twice → duplicate transcript text → AI extracts
double tasks. The unique constraint enforces idempotency at the DB level; the
API also pre-checks (session_id, sequence) for fast happy-path 201 reuse.

Defensive de-dup before adding the constraint — keep the newest row per
(session_id, sequence) (the most recent retry is the one whose state we trust:
QUEUED rows are committed only after Kafka ACK; older rows stuck in PENDING
or STORED indicate the previous attempt rolled back partway).

Revision ID: e1f2a3b4c5d6
Revises: d1a2b3c4e5f6
Create Date: 2026-05-07 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


revision: str = "e1f2a3b4c5d6"
down_revision: Union[str, None] = "d1a2b3c4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop duplicates (keep newest by created_at). Deterministic tiebreak by
    # id so two rows with identical created_at don't both survive.
    op.execute(
        """
        DELETE FROM audio_chunks a
        USING audio_chunks b
        WHERE a.session_id = b.session_id
          AND a.sequence = b.sequence
          AND (
              a.created_at < b.created_at
              OR (a.created_at = b.created_at AND a.id < b.id)
          );
        """
    )
    # Composite unique constraint — second insert for the same
    # (session_id, sequence) raises IntegrityError, which the API catches and
    # converts to a normal 201 ACK using the existing row.
    op.create_unique_constraint(
        "uq_audio_chunks_session_sequence",
        "audio_chunks",
        ["session_id", "sequence"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_audio_chunks_session_sequence",
        "audio_chunks",
        type_="unique",
    )
