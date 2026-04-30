"""Identity read helpers — raw SQL so app.shared stays free of app.domains.

Returned DTOs are frozen dataclasses; ORM types stay in their domain modules.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class DepartmentNode:
    id: UUID
    parent_id: UUID | None
    head_id: UUID | None


async def walk_department_chain(
    db: AsyncSession,
    start_dept_id: UUID,
    *,
    max_depth: int = 32,
) -> list[DepartmentNode]:
    """Walk departments.parent_id from start_dept_id upward.

    Returns the chain ordered child → root, capped at max_depth so a
    pathological cycle cannot loop forever. Empty if start_dept_id missing.
    """
    sql = text(
        """
        WITH RECURSIVE chain(id, parent_id, head_id, depth) AS (
            SELECT id, parent_id, head_id, 0
              FROM departments
             WHERE id = :start
            UNION ALL
            SELECT d.id, d.parent_id, d.head_id, c.depth + 1
              FROM departments d
              JOIN chain c ON d.id = c.parent_id
             WHERE c.depth < :max_depth
        )
        SELECT id, parent_id, head_id FROM chain ORDER BY depth ASC
        """
    )
    res = await db.execute(sql, {"start": start_dept_id, "max_depth": max_depth})
    return [DepartmentNode(id=row[0], parent_id=row[1], head_id=row[2]) for row in res.all()]


async def find_active_rahbar_ids(db: AsyncSession) -> list[UUID]:
    """User ids of every active Rahbar, ordered by created_at."""
    sql = text(
        "SELECT id FROM users "
        "WHERE role = 'RAHBAR' AND is_active = TRUE "
        "ORDER BY created_at ASC"
    )
    res = await db.execute(sql)
    return [row[0] for row in res.all()]
