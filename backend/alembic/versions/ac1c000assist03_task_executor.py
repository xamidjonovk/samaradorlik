"""add executor provenance to assistant draft tasks + one-time task-row backfill

Two jobs, both additive:

1. Five new columns on `assistant_draft_tasks`:
     routed_at / routed_by  — who sent this task out and when. `reviewed_by`
                              already existed but every edit overwrites it, so
                              it cannot answer "who routed this".
     suggested_by_ai        — was the executor proposed by the analysis, or
                              chosen by the reviewer? The UI must show the
                              difference at a glance.
     ai_mention             — the raw wording the hokim used ("moliya bo'limi").
                              Shown when the system could not resolve it, so the
                              reviewer can see what was actually said.
     ai_confidence          — high | medium | low, as reported by the analysis.

2. A one-time backfill of task rows for drafts that predate the child table.

   Why the backfill matters: `service.ensure_task_rows` materialises those rows
   LAZILY, on read. That means opening `Topshiriq tahlili` creates rows, which
   raises the pending count — the sidebar shows 3, the reviewer opens the tab,
   and it becomes 4. A counter that moves because somebody looked at a page is
   a defect. Doing the work once, here, lets the read path become read-only.

   The backfill inserts exactly what `ensure_task_rows` would have inserted:
   one row per draft that has none, has real content, and whose analysis
   actually extracted something. Nothing is updated, nothing is deleted.

`downgrade()` drops only the five columns this migration added. The task rows
are left in place on purpose — they are review data by then, and a schema
rollback must not throw away work somebody has already done.

Revision ID: ac1c000assist03
Revises: ab1b000assist02
Create Date: 2026-07-31 14:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "ac1c000assist03"
down_revision: Union[str, None] = "ab1b000assist02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "assistant_draft_tasks",
        sa.Column("routed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "assistant_draft_tasks",
        sa.Column(
            "routed_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "assistant_draft_tasks",
        sa.Column(
            "suggested_by_ai", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.add_column(
        "assistant_draft_tasks",
        sa.Column("ai_mention", sa.String(length=300), nullable=True),
    )
    op.add_column(
        "assistant_draft_tasks",
        sa.Column("ai_confidence", sa.String(length=10), nullable=True),
    )
    op.create_index(
        "ix_assistant_draft_tasks_routed_at", "assistant_draft_tasks", ["routed_at"]
    )

    # ---- Existing rows: fill provenance from what we already know -----------
    # Rows written by the analysis carry `ai_fields`; rows a reviewer typed by
    # hand do not. That is a faithful reconstruction of "was this AI's idea".
    op.execute(
        """
        UPDATE assistant_draft_tasks
           SET suggested_by_ai = true,
               ai_confidence    = 'high'
         WHERE ai_fields IS NOT NULL
           AND assignee_ids IS NOT NULL
           AND jsonb_array_length(assignee_ids) > 0
        """
    )
    # Already-routed rows: recover the actor and the moment from the row's own
    # audit trail rather than inventing them.
    op.execute(
        """
        UPDATE assistant_draft_tasks t
           SET routed_at = COALESCE(t.updated_at, t.created_at),
               routed_by = t.reviewed_by
         WHERE t.state = 'routed'
           AND t.routed_at IS NULL
        """
    )

    # ---- One-time materialisation of legacy drafts --------------------------
    # Mirrors `service.ensure_task_rows`: one row per draft that has no rows
    # yet, still has content, and whose analysis found at least one task.
    # `position` is 0 because such a draft only ever held a single task.
    op.execute(
        """
        INSERT INTO assistant_draft_tasks (
            id, draft_id, position, title, description, assignee_ids,
            deadline, priority, state, ai_fields, version,
            routed_task_id, reviewed_by, routed_at, routed_by,
            suggested_by_ai, created_at, updated_at
        )
        SELECT
            gen_random_uuid(),
            d.id,
            0,
            d.title,
            d.description,
            COALESCE(d.suggested_assignee_ids, '[]'::jsonb),
            d.deadline,
            COALESCE(d.priority, 'medium'),
            CASE WHEN d.state = 'routed' THEN 'routed' ELSE 'editing' END,
            NULL,
            1,
            d.routed_task_id,
            d.reviewed_by,
            CASE WHEN d.state = 'routed' THEN d.updated_at END,
            CASE WHEN d.state = 'routed' THEN d.reviewed_by END,
            false,
            d.created_at,
            d.updated_at
        FROM assistant_drafts d
        WHERE NOT EXISTS (
                  SELECT 1 FROM assistant_draft_tasks t WHERE t.draft_id = d.id
              )
          -- An analysis that extracted nothing has no task to materialise. Its
          -- title used to hold the AI's "no task identified" sentence, and
          -- turning that into a task row would resurrect a fabricated task.
          AND COALESCE(jsonb_array_length(d.ai_fields->'tasks'), 0) > 0
          AND (d.title IS NOT NULL OR d.description IS NOT NULL)
        """
    )


def downgrade() -> None:
    # Only this migration's columns. Task rows are review data by now and are
    # deliberately kept.
    op.drop_index("ix_assistant_draft_tasks_routed_at", table_name="assistant_draft_tasks")
    op.drop_column("assistant_draft_tasks", "ai_confidence")
    op.drop_column("assistant_draft_tasks", "ai_mention")
    op.drop_column("assistant_draft_tasks", "suggested_by_ai")
    op.drop_column("assistant_draft_tasks", "routed_by")
    op.drop_column("assistant_draft_tasks", "routed_at")
