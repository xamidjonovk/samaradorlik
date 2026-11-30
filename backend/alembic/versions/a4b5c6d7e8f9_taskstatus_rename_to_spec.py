"""rename TaskStatus to TASK_FLOW spec: REVIEW→IN_REVIEW, DONE→COMPLETED;
remap legacy BLOCKER/OVERDUE rows onto IN_PROGRESS + sub-state flags.

Revision ID: a4b5c6d7e8f9
Revises: f3d4e5a6b7c8
Create Date: 2026-04-30 12:00:00.000000

TASK_FLOW.md §2.1 + §2.2 alignment (projects-zqd):

* Adds IN_REVIEW, COMPLETED, BLOCKED enum values.
* tasks.status: BLOCKER → IN_PROGRESS (+ insert active BLOCKED TaskFlag),
  OVERDUE → IN_PROGRESS (+ insert active DELAYED TaskFlag),
  REVIEW → IN_REVIEW, DONE → COMPLETED.
* task_assignees.status: BLOCKER → BLOCKED, OVERDUE → IN_PROGRESS,
  REVIEW → IN_PROGRESS, DONE → COMPLETED.

Old enum values (BLOCKER, REVIEW, DONE, OVERDUE) are not dropped —
Postgres cannot drop individual enum values without recreating the type;
leaving them is harmless once application code stops emitting them.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "a4b5c6d7e8f9"
down_revision: Union[str, None] = "f3d4e5a6b7c8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ALTER TYPE ADD VALUE must run outside any wrapping transaction.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE taskstatus ADD VALUE IF NOT EXISTS 'IN_REVIEW'")
        op.execute("ALTER TYPE taskstatus ADD VALUE IF NOT EXISTS 'COMPLETED'")
        op.execute("ALTER TYPE taskstatus ADD VALUE IF NOT EXISTS 'BLOCKED'")

    # gen_random_uuid() ships with Postgres 13+ in pg_catalog. Older clusters
    # need pgcrypto; create extension defensively.
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    # Insert sub-state flags BEFORE remapping the source statuses, so the
    # WHERE clause still finds rows. Use NOT EXISTS to stay idempotent if
    # an active flag of the same type already exists for the task.
    op.execute(
        """
        INSERT INTO task_flags (id, task_id, flag_type, set_at, reason)
        SELECT gen_random_uuid(), t.id, 'blocked', NOW(),
               'Migrated from legacy BLOCKER status'
          FROM tasks t
         WHERE t.status = 'BLOCKER'
           AND NOT EXISTS (
             SELECT 1 FROM task_flags f
              WHERE f.task_id = t.id
                AND f.flag_type = 'blocked'
                AND f.resolved_at IS NULL
           )
        """
    )
    op.execute(
        """
        INSERT INTO task_flags (id, task_id, flag_type, set_at, reason)
        SELECT gen_random_uuid(), t.id, 'delayed', NOW(),
               'Migrated from legacy OVERDUE status'
          FROM tasks t
         WHERE t.status = 'OVERDUE'
           AND NOT EXISTS (
             SELECT 1 FROM task_flags f
              WHERE f.task_id = t.id
                AND f.flag_type = 'delayed'
                AND f.resolved_at IS NULL
           )
        """
    )

    # Remap tasks.status onto canonical TASK_FLOW values.
    op.execute("UPDATE tasks SET status='IN_PROGRESS' WHERE status IN ('BLOCKER','OVERDUE')")
    op.execute("UPDATE tasks SET status='IN_REVIEW' WHERE status='REVIEW'")
    op.execute("UPDATE tasks SET status='COMPLETED' WHERE status='DONE'")

    # Remap task_assignees.status (per-executor). BLOCKER stays granular as
    # BLOCKED so aggregation can still detect "any executor blocked".
    op.execute("UPDATE task_assignees SET status='BLOCKED' WHERE status='BLOCKER'")
    op.execute("UPDATE task_assignees SET status='IN_PROGRESS' WHERE status='OVERDUE'")
    op.execute("UPDATE task_assignees SET status='IN_PROGRESS' WHERE status='REVIEW'")
    op.execute("UPDATE task_assignees SET status='COMPLETED' WHERE status='DONE'")


def downgrade() -> None:
    # Best-effort revert: legacy enum values were never dropped, so we can
    # write them back. Sub-state flags inserted by upgrade are kept (they
    # are the canonical record going forward).
    op.execute("UPDATE task_assignees SET status='REVIEW' WHERE status='IN_REVIEW'")
    op.execute("UPDATE task_assignees SET status='DONE' WHERE status='COMPLETED'")
    op.execute("UPDATE task_assignees SET status='BLOCKER' WHERE status='BLOCKED'")
    op.execute("UPDATE tasks SET status='REVIEW' WHERE status='IN_REVIEW'")
    op.execute("UPDATE tasks SET status='DONE' WHERE status='COMPLETED'")
