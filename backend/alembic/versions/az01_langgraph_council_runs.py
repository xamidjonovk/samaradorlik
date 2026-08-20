"""add durable LangGraph council execution audit tables

Revision ID: az01langgraphcouncil
Revises: ay01tasknumbers
Create Date: 2026-08-20
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "az01langgraphcouncil"
down_revision = "ay01tasknumbers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_agent_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("council_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ai_council_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_key", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="queued"),
        sa.Column("model", sa.String(128)), sa.Column("prompt_version", sa.String(64), nullable=False, server_default="v1"),
        sa.Column("input_hash", sa.String(64), nullable=False), sa.Column("output", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("error_code", sa.String(64)), sa.Column("latency_ms", sa.Integer()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("completed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_ai_agent_run_council_created", "ai_agent_runs", ["council_run_id", "created_at"])
    op.create_table(
        "ai_council_run_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("council_run_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("ai_council_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False), sa.Column("payload", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ai_council_event_run_created", "ai_council_run_events", ["council_run_id", "created_at"])


def downgrade() -> None:
    op.drop_table("ai_council_run_events")
    op.drop_table("ai_agent_runs")
