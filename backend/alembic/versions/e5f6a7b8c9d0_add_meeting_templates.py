"""add meeting_templates table and audio_sessions.template_id

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-05-12

Projects: projects-asi3
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "e5f6a7b8c9d0"
down_revision = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Create meeting_templates table
    op.create_table(
        "meeting_templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("meeting_type", sa.String(100), nullable=False, server_default="custom"),
        sa.Column("expected_participants", postgresql.JSONB, nullable=True),
        sa.Column("agenda_structure", sa.Text, nullable=True),
        sa.Column("typical_task_types", postgresql.JSONB, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_meeting_templates_user_id", "meeting_templates", ["user_id"]
    )

    # 2. Add template_id FK to audio_sessions
    op.add_column(
        "audio_sessions",
        sa.Column(
            "template_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("meeting_templates.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_audio_sessions_template_id", "audio_sessions", ["template_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_audio_sessions_template_id", table_name="audio_sessions")
    op.drop_column("audio_sessions", "template_id")
    op.drop_index("ix_meeting_templates_user_id", table_name="meeting_templates")
    op.drop_table("meeting_templates")
