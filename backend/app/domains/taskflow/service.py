"""Task-flow assignment policy.

Given an *assigner* (task creator), resolve the set of users they may place on a
task's assignee list. The active rule is the most specific enabled TaskFlowRule
matching the assigner's (role, department); if none match, a safe built-in
default applies. The creator is always excluded unless a rule opts in.

This module is the single source of truth for assignment legality. The
TaskCreate endpoint calls ``validate_assignment`` (the security boundary); the
web/mobile dropdowns call ``get_assignable_users`` for UX parity.
"""
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.departments.models import Department
from app.domains.taskflow.models import TaskFlowRule
from app.domains.users.models import User
from app.shared.core.rbac import Role


@dataclass(frozen=True)
class _Policy:
    min_level: int
    max_level: int
    allow_cross_dept: bool
    allow_assign_creator: bool


# Roles that may always assign across departments when no explicit rule narrows
# them. Department heads are intentionally absent: they are dept-scoped.
_ORG_WIDE_ROLES = {Role.SUPER_ADMIN, Role.RAHBAR}


async def _department_subtree_ids(db: AsyncSession, root_id: uuid.UUID) -> set[uuid.UUID]:
    """Return root_id plus all descendant department ids (BFS over parent_id)."""
    ids: set[uuid.UUID] = {root_id}
    frontier = [root_id]
    while frontier:
        rows = (
            await db.execute(
                select(Department.id).where(Department.parent_id.in_(frontier))
            )
        ).scalars().all()
        fresh = [d for d in rows if d not in ids]
        ids.update(fresh)
        frontier = fresh
    return ids


async def _resolve_policy(db: AsyncSession, assigner: User) -> _Policy:
    """Pick the most specific enabled rule for this assigner, else the default."""
    rules = (
        await db.execute(
            select(TaskFlowRule).where(
                TaskFlowRule.enabled.is_(True),
                TaskFlowRule.scope_role.in_([None, assigner.role]),
                TaskFlowRule.scope_department_id.in_([None, assigner.department_id]),
            )
        )
    ).scalars().all()

    if rules:
        # Specificity: role-match + dept-match each add a point; ties broken by
        # the lower priority value, then a stable id sort for determinism.
        def specificity(r: TaskFlowRule) -> tuple:
            score = (r.scope_role is not None) + (r.scope_department_id is not None)
            return (-score, r.priority, str(r.id))

        r = sorted(rules, key=specificity)[0]
        return _Policy(r.min_level, r.max_level, r.allow_cross_dept, r.allow_assign_creator)

    # ---- Built-in default when no rule is configured ----
    # Org-wide roles may assign anyone (any level, cross-dept); everyone else is
    # confined to their own department subtree. Creator never auto-included.
    if assigner.role in _ORG_WIDE_ROLES:
        return _Policy(1, 9, allow_cross_dept=True, allow_assign_creator=False)
    return _Policy(1, 9, allow_cross_dept=False, allow_assign_creator=False)


async def get_assignable_users(db: AsyncSession, assigner: User) -> list[User]:
    """Active users the assigner may put on an assignee list, per active policy."""
    policy = await _resolve_policy(db, assigner)

    q = select(User).where(
        User.is_active.is_(True),
        User.deleted_at.is_(None),
        User.assignment_locked.is_(False),
        User.level >= policy.min_level,
        User.level <= policy.max_level,
    )

    if not policy.allow_cross_dept:
        if assigner.department_id is None:
            # No department → can only target self's (empty) scope. Nobody.
            return []
        dept_ids = await _department_subtree_ids(db, assigner.department_id)
        q = q.where(User.department_id.in_(dept_ids))

    users = list((await db.execute(q.order_by(User.level.asc(), User.full_name.asc()))).scalars().all())

    if not policy.allow_assign_creator:
        users = [u for u in users if u.id != assigner.id]

    return users


async def validate_assignment(
    db: AsyncSession, assigner: User, assignee_ids: list[uuid.UUID]
) -> None:
    """Raise ValueError if any assignee is outside the assigner's allowed set.

    SUPER_ADMIN bypasses the gate (full override) but the creator-exclusion rule
    still holds unless the chosen policy allows self-assignment.
    """
    if not assignee_ids:
        return

    policy = await _resolve_policy(db, assigner)
    if assigner.role == Role.SUPER_ADMIN:
        if not policy.allow_assign_creator and assigner.id in set(assignee_ids):
            raise ValueError("Vazifa yaratuvchini ijrochi sifatida tanlab bo‘lmaydi")
        return

    allowed = {u.id for u in await get_assignable_users(db, assigner)}
    illegal = [i for i in assignee_ids if i not in allowed]
    if illegal:
        raise ValueError(
            "Ushbu ijrochilarni tayinlash mumkin emas (oqim sozlamalari): "
            + ", ".join(str(i) for i in illegal)
        )
