"""add audio_sessions.error_reason

Revision ID: g1h2i3j4k5l6
Revises: f0a1b2c3d4e5
Create Date: 2026-05-13 00:00:00.000000

Adds error_reason VARCHAR(255) nullable to audio_sessions.
Populated when status transitions to 'error' so callers know WHY
(e.g. 'audio_too_short', 'gemini_empty_response').
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "g1h2i3j4k5l6"
down_revision = "f0a1b2c3d4e5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "audio_sessions",
        sa.Column("error_reason", sa.String(255), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("audio_sessions", "error_reason")
