"""add task_responses relevance columns + IRRELEVANT_RESPONSE flag

samaradorlik-6fo.1 (RR-1). Async Gemini relevance analysis persists its verdict
on the response row; a low score raises a TaskFlag IRRELEVANT_RESPONSE.

  - task_responses.relevance_score      int, null (0–100)
  - task_responses.relevance_verdict    enum relevanceverdict (relevant|irrelevant), null
  - task_responses.relevance_reasoning  text, null
  - task_responses.relevance_status     enum relevancestatus (pending|done|failed), default pending
  - task_responses.analyzed_at          datetime, null
  - taskflagtype += IRRELEVANT_RESPONSE

Revision ID: d8e9f0a1b2c3
Revises: c7d8e9f0a1b2
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d8e9f0a1b2c3"
down_revision: Union[str, None] = "c7d8e9f0a1b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


relevance_verdict = sa.Enum(
    "relevant", "irrelevant", name="relevanceverdict"
)
relevance_status = sa.Enum(
    "pending", "done", "failed", name="relevancestatus"
)


def upgrade() -> None:
    bind = op.get_bind()
    relevance_verdict.create(bind, checkfirst=True)
    relevance_status.create(bind, checkfirst=True)

    op.add_column(
        "task_responses",
        sa.Column("relevance_score", sa.Integer(), nullable=True),
    )
    op.add_column(
        "task_responses",
        sa.Column(
            "relevance_verdict",
            sa.Enum("relevant", "irrelevant", name="relevanceverdict", create_type=False),
            nullable=True,
        ),
    )
    op.add_column(
        "task_responses",
        sa.Column("relevance_reasoning", sa.Text(), nullable=True),
    )
    op.add_column(
        "task_responses",
        sa.Column(
            "relevance_status",
            sa.Enum("pending", "done", "failed", name="relevancestatus", create_type=False),
            nullable=False,
            server_default="pending",
        ),
    )
    op.add_column(
        "task_responses",
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=True),
    )

    # taskflagtype enum gains the irrelevant-response value.
    op.execute(
        "ALTER TYPE taskflagtype ADD VALUE IF NOT EXISTS 'irrelevant_response'"
    )
    # notificationtype enum gains the executor "resubmit" notification value.
    op.execute(
        "ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS 'response_irrelevant'"
    )


def downgrade() -> None:
    op.drop_column("task_responses", "analyzed_at")
    op.drop_column("task_responses", "relevance_status")
    op.drop_column("task_responses", "relevance_reasoning")
    op.drop_column("task_responses", "relevance_verdict")
    op.drop_column("task_responses", "relevance_score")
    relevance_status.drop(op.get_bind(), checkfirst=True)
    relevance_verdict.drop(op.get_bind(), checkfirst=True)
    # taskflagtype value left in place — Postgres cannot drop enum values.
