"""Keep departments.head_id in sync with a user's BOLIM_BOSHLIGHI role.

Single source of truth for the rule:

  - A user with role BOLIM_BOSHLIGHI is the head of their own department:
    that department's head_id is set to the user's id (last-write-wins —
    any previous head of that dept is silently displaced).
  - A BOLIM_BOSHLIGHI user MUST have a department_id; otherwise the caller
    should reject the change (see require_dept_for_head).
  - When a user stops being BOLIM_BOSHLIGHI (role change) or moves to a
    different department, any department still pointing head_id at that
    user is cleared, EXCEPT the department they now head (if any).

Call sync_head_for_user AFTER the user's role/department_id have been set
to their final values, but BEFORE commit, inside the same transaction.
"""
from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.departments.models import Department
from app.domains.users.models import User
from app.shared.core.rbac import Role


def require_dept_for_head(role: Role | None, department_id: UUID | None) -> None:
    """Reject with 400 if a user is being made a head with no department."""
    if role == Role.BOLIM_BOSHLIGHI and department_id is None:
        raise HTTPException(
            status_code=400,
            detail="A bolim_boshlighi must have a department assigned.",
        )


async def sync_head_for_user(db: AsyncSession, user: User) -> None:
    """Reconcile department head_id pointers for one user's current state.

    Idempotent. Does not commit — runs within the caller's transaction.
    """
    is_head = user.role == Role.BOLIM_BOSHLIGHI and user.department_id is not None
    keep_dept_id = user.department_id if is_head else None

    # Clear this user from every department they should no longer head.
    clear = update(Department).where(Department.head_id == user.id)
    if keep_dept_id is not None:
        clear = clear.where(Department.id != keep_dept_id)
    await db.execute(clear.values(head_id=None))

    # Point their current department at them (displaces any prior head).
    if keep_dept_id is not None:
        await db.execute(
            update(Department)
            .where(Department.id == keep_dept_id)
            .values(head_id=user.id)
        )
