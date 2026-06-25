"""add ai_meeting_reports table (projects-s1pj)

Revision ID: b1c2d3e4f5a6
Revises: a1b2c3d4e5f6
Create Date: 2026-05-07 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "b1c2d3e4f5a6"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ai_meeting_reports",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=True),
        sa.Column("transcript_id", sa.UUID(), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("report_type", sa.String(100), nullable=False),
        sa.Column("department_name", sa.String(255), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_meeting_reports_session_id", "ai_meeting_reports", ["session_id"])
    op.create_index("ix_ai_meeting_reports_transcript_id", "ai_meeting_reports", ["transcript_id"])
    op.create_index("ix_ai_meeting_reports_created_by", "ai_meeting_reports", ["created_by"])


def downgrade() -> None:
    op.drop_index("ix_ai_meeting_reports_created_by", table_name="ai_meeting_reports")
    op.drop_index("ix_ai_meeting_reports_transcript_id", table_name="ai_meeting_reports")
    op.drop_index("ix_ai_meeting_reports_session_id", table_name="ai_meeting_reports")
    op.drop_table("ai_meeting_reports")
