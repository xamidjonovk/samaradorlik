"""add pipeline_runs table — durable workflow state

Revision ID: i3j4k5l6m7n8
Revises: h2i3j4k5l6m7
Create Date: 2026-05-18 00:00:00.000000

Projects: projects-n01j

Adds pipeline_runs table that tracks per-session AI processing workflow
progress as ordered checkpoints.  Provides crash-safe resume without
requiring a Temporal server deployment.

Columns
-------
id              UUID PK
session_id      UUID FK → audio_sessions (CASCADE, UNIQUE — one run per session)
status          ENUM pipelinerunstatus (pending | running | completed | failed | retrying)
current_step    VARCHAR(50) nullable — last step attempted
step_completions JSONB nullable — map of step_name → {completed_at, result}
error_reason    VARCHAR(512) nullable
retry_count     INTEGER default 0
started_at      TIMESTAMPTZ server_default now()
completed_at    TIMESTAMPTZ nullable
updated_at      TIMESTAMPTZ server_default now()
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID

revision = "i3j4k5l6m7n8"
down_revision = "h2i3j4k5l6m7"
branch_labels = None
depends_on = None

_STATUS_ENUM = sa.Enum(
    "pending", "running", "completed", "failed", "retrying",
    name="pipelinerunstatus",
    create_type=False,
)


def upgrade() -> None:
    # 1. Create the enum type idempotently via a PL/pgSQL block.
    #    SA 2.0's _on_table_create event ignores create_type=False, so we
    #    avoid passing sa.Enum to create_table entirely and use VARCHAR here.
    op.execute(sa.text(
        "DO $$ BEGIN "
        "  CREATE TYPE pipelinerunstatus "
        "    AS ENUM ('pending', 'running', 'completed', 'failed', 'retrying'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; "
        "END $$"
    ))

    # 2. Create the table with status as VARCHAR to skip SA's implicit
    #    CREATE TYPE hook in _on_table_create.
    op.create_table(
        "pipeline_runs",
        sa.Column("id", PGUUID(as_uuid=True), primary_key=True),
        sa.Column(
            "session_id",
            PGUUID(as_uuid=True),
            sa.ForeignKey("audio_sessions.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "status",
            sa.String(20),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("current_step", sa.String(50), nullable=True),
        sa.Column("step_completions", JSONB, nullable=True),
        sa.Column("error_reason", sa.String(512), nullable=True),
        sa.Column("retry_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # 3. Cast the VARCHAR column to the enum type now that both exist.
    #    Must drop the server_default first (VARCHAR default can't auto-cast),
    #    perform the type change, then restore the default as enum literal.
    op.execute(sa.text(
        "ALTER TABLE pipeline_runs ALTER COLUMN status DROP DEFAULT"
    ))
    op.execute(sa.text(
        "ALTER TABLE pipeline_runs "
        "ALTER COLUMN status TYPE pipelinerunstatus "
        "USING status::pipelinerunstatus"
    ))
    op.execute(sa.text(
        "ALTER TABLE pipeline_runs "
        "ALTER COLUMN status SET DEFAULT 'pending'::pipelinerunstatus"
    ))

    op.create_index("ix_pipeline_runs_session_id", "pipeline_runs", ["session_id"])
    op.create_index("ix_pipeline_runs_status", "pipeline_runs", ["status"])


def downgrade() -> None:
    op.drop_index("ix_pipeline_runs_status", table_name="pipeline_runs")
    op.drop_index("ix_pipeline_runs_session_id", table_name="pipeline_runs")
    op.drop_table("pipeline_runs")
    _STATUS_ENUM.drop(op.get_bind(), checkfirst=True)
