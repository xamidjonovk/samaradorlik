"""Staff monitoring — hierarchy resolution and weighted activity aggregation.

Business logic lives here; api.py stays a thin transport layer.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.users.models import User

# Depth ceiling for manager-chain walks. Guards against a pre-existing cycle in
# data written before the guard shipped, which would otherwise spin forever.
MAX_CHAIN_DEPTH = 64


class ManagerAssignmentError(ValueError):
    """Raised when a manager assignment would create a cycle or cross departments."""


async def assign_manager(
    db: AsyncSession, user_id: uuid.UUID, manager_id: uuid.UUID | None
) -> User:
    """Point `user_id` at `manager_id`. Pass None to clear.

    Rejects self-reference, indirect cycles, and cross-department managers.
    Flushes but does not commit — the caller owns the transaction.
    """
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise ManagerAssignmentError(f"user {user_id} not found")

    if manager_id is None:
        user.manager_id = None
        await db.flush()
        return user

    if manager_id == user_id:
        raise ManagerAssignmentError("a user cannot manage themselves")

    manager = (await db.execute(select(User).where(User.id == manager_id))).scalar_one_or_none()
    if manager is None:
        raise ManagerAssignmentError(f"manager {manager_id} not found")

    if manager.department_id != user.department_id:
        raise ManagerAssignmentError("manager must belong to the same department")

    # Walk upward from the prospective manager. If we reach `user`, the edge
    # would close a loop.
    cursor: uuid.UUID | None = manager.manager_id
    for _ in range(MAX_CHAIN_DEPTH):
        if cursor is None:
            break
        if cursor == user_id:
            raise ManagerAssignmentError("assignment would create a reporting cycle")
        cursor = (
            await db.execute(select(User.manager_id).where(User.id == cursor))
        ).scalar_one_or_none()
    else:
        raise ManagerAssignmentError("reporting chain exceeds maximum depth")

    user.manager_id = manager_id
    await db.flush()
    return user
