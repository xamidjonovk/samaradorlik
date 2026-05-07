"""add audio pipeline tables (AudioSession, AudioChunk, AudioTranscript)

Revision ID: a1b2c3d4e5f6
Revises: c1d2e3f4a5b6
Create Date: 2026-05-07 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "c1d2e3f4a5b6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ---- enums (idempotent — asyncpg statement cache re-fires CREATE TYPE
    # on retry inside the same alembic run, which raises DuplicateObjectError
    # even when the type does not exist in Postgres yet) -----------------------
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE audiosessionstatus AS ENUM
                ('recording', 'ended', 'processing', 'done', 'error');
        EXCEPTION WHEN duplicate_object THEN null; END $$;
        """
    )
    op.execute(
        """
        DO $$ BEGIN
            CREATE TYPE audiochunkstatus AS ENUM
                ('pending', 'stored', 'queued', 'error');
        EXCEPTION WHEN duplicate_object THEN null; END $$;
        """
    )

    # ---- audio_sessions ------------------------------------------------------
    op.create_table(
        "audio_sessions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(
                "recording", "ended", "processing", "done", "error",
                name="audiosessionstatus",
                create_type=False,
            ),
            nullable=False,
            server_default="recording",
        ),
        sa.Column("title", sa.String(255), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audio_sessions_user_id", "audio_sessions", ["user_id"])

    # ---- audio_chunks --------------------------------------------------------
    op.create_table(
        "audio_chunks",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(64), nullable=True),
        sa.Column("minio_key", sa.String(512), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            postgresql.ENUM(
                "pending", "stored", "queued", "error",
                name="audiochunkstatus",
                create_type=False,
            ),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["audio_sessions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audio_chunks_session_id", "audio_chunks", ["session_id"])

    # ---- audio_transcripts ---------------------------------------------------
    op.create_table(
        "audio_transcripts",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("session_id", sa.UUID(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "is_final", sa.Boolean(), nullable=False, server_default="false"
        ),
        sa.Column("speaker_id", sa.String(64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["audio_sessions.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_audio_transcripts_session_id", "audio_transcripts", ["session_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_audio_transcripts_session_id", table_name="audio_transcripts")
    op.drop_table("audio_transcripts")
    op.drop_index("ix_audio_chunks_session_id", table_name="audio_chunks")
    op.drop_table("audio_chunks")
    op.drop_index("ix_audio_sessions_user_id", table_name="audio_sessions")
    op.drop_table("audio_sessions")
    op.execute("DROP TYPE IF EXISTS audiochunkstatus")
    op.execute("DROP TYPE IF EXISTS audiosessionstatus")
