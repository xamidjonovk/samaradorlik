"""merge gemini migration and meeting templates heads

Revision ID: f0a1b2c3d4e5
Revises: a2b3c4d5e6f7, e5f6a7b8c9d0
Create Date: 2026-05-12 23:10:00.000000

Merges:
  - a2b3c4d5e6f7 (gemini migration columns — audio_transcripts utterances,
    ai_task_candidates segment/assignee, audio_sessions heartbeat)
  - e5f6a7b8c9d0 (add meeting_templates + audio_sessions.template_id)

No schema changes — pure merge point to restore a single alembic head.
"""
from __future__ import annotations

from alembic import op  # noqa: F401

# revision identifiers, used by Alembic.
revision = "f0a1b2c3d4e5"
down_revision = ("a2b3c4d5e6f7", "e5f6a7b8c9d0")
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
