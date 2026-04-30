"""Multi-aggregate task-flow operations that mutate tasks + blockers + flags.

Hosted here (rather than in any single domain) so peer domains stay
independent. Implementation goes through raw SQL because app.shared cannot
import app.domains.* — the audit-log / blocker / task / task_flags rows are
written via INSERT/UPDATE rather than ORM-level mutation.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.task_flow.flags import BLOCKED, clear_task_flag


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def resolve_dependency_blockers_for(
    db: AsyncSession,
    parent_task_id: UUID,
    *,
    resolver_id: UUID | None = None,
    now: datetime | None = None,
) -> list[UUID]:
    """Auto-resolve open DEPENDENCY_OVERDUE blockers sourced from this parent.

    Called when the parent transitions to COMPLETED or its deadline is
    extended past now. Mirrors the prior blockers.service implementation
    but lives in shared so peer domains don't reach into each other.

    Returns the ids of the blockers we resolved (callers don't currently use
    the list, but it's useful for tests + future event publishing).
    """
    if now is None:
        now = _utcnow()

    blockers_res = await db.execute(
        text(
            "SELECT id, task_id, paused_at "
            "FROM blockers "
            "WHERE source_task_id = :parent "
            "  AND type = 'DEPENDENCY_OVERDUE' "
            "  AND resolved_at IS NULL"
        ),
        {"parent": parent_task_id},
    )
    rows = blockers_res.all()
    if not rows:
        return []

    resolved_ids: list[UUID] = []
    for blocker_id, task_id, paused_at in rows:
        if paused_at is not None:
            paused_minutes = int((now - paused_at).total_seconds() / 60)
            await db.execute(
                text(
                    "UPDATE blockers "
                    "SET resolver_id = :resolver, "
                    "    resolved_at = :now, "
                    "    status = 'RESOLVED', "
                    "    paused_minutes = :paused_minutes "
                    "WHERE id = :blocker_id"
                ),
                {
                    "resolver": resolver_id,
                    "now": now,
                    "paused_minutes": paused_minutes,
                    "blocker_id": blocker_id,
                },
            )
            if task_id is not None:
                await db.execute(
                    text(
                        "UPDATE tasks "
                        "SET total_paused_minutes = total_paused_minutes + :paused_minutes, "
                        "    deadline_paused_at = NULL "
                        "WHERE id = :task_id"
                    ),
                    {"paused_minutes": paused_minutes, "task_id": task_id},
                )
        else:
            await db.execute(
                text(
                    "UPDATE blockers "
                    "SET resolver_id = :resolver, "
                    "    resolved_at = :now, "
                    "    status = 'RESOLVED' "
                    "WHERE id = :blocker_id"
                ),
                {"resolver": resolver_id, "now": now, "blocker_id": blocker_id},
            )

        if task_id is not None:
            other = await db.execute(
                text(
                    "SELECT 1 FROM blockers "
                    "WHERE task_id = :task_id "
                    "  AND id <> :blocker_id "
                    "  AND status <> 'RESOLVED' "
                    "  AND paused_at IS NOT NULL "
                    "  AND resolved_at IS NULL "
                    "LIMIT 1"
                ),
                {"task_id": task_id, "blocker_id": blocker_id},
            )
            if other.scalar_one_or_none() is None:
                await clear_task_flag(
                    db,
                    task_id=task_id,
                    flag_type=BLOCKED,
                    resolved_by=resolver_id,
                )

        await db.execute(
            text(
                "INSERT INTO audit_logs "
                "(id, entity_type, entity_id, action, new_data, user_id, created_at) "
                "VALUES (:id, 'blocker', :entity_id, 'auto_resolved', "
                "        CAST(:new_data AS JSONB), :user_id, :now)"
            ),
            {
                "id": uuid.uuid4(),
                "entity_id": str(blocker_id),
                "new_data": json.dumps(
                    {
                        "task_id": str(task_id) if task_id else None,
                        "source_task_id": str(parent_task_id),
                        "trigger": "parent_completed_or_extended",
                    }
                ),
                "user_id": resolver_id,
                "now": now,
            },
        )

        resolved_ids.append(blocker_id)

    return resolved_ids
