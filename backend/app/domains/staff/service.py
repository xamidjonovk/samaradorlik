"""Staff monitoring — hierarchy resolution and weighted activity aggregation.

Business logic lives here; api.py stays a thin transport layer.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.models import AuditLog
from app.domains.departments.models import Department
from app.domains.staff.models import ActivityWeight
from app.domains.staff.schemas import StaffDeptNode, StaffMember, StaffTreeResponse
from app.domains.users.models import User
from app.shared.core.rbac import Role

# Depth ceiling for manager-chain walks. Guards against a pre-existing cycle in
# data written before the guard shipped, which would otherwise spin forever.
MAX_CHAIN_DEPTH = 64

# Roles that see the whole organisation, mirroring org_tree/api.py:27.
_FULL_SCOPE_ROLES = {Role.SUPER_ADMIN, Role.RAHBAR}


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


@dataclass(frozen=True)
class DayPoint:
    """One user's weighted activity for one day in one category."""

    user_id: uuid.UUID
    day: date
    score: int
    count: int
    category: str


def _subtree_from_children(
    children: dict[uuid.UUID | None, list[uuid.UUID]], root_id: uuid.UUID
) -> set[uuid.UUID]:
    """All ids at or below `root_id`, walking a precomputed parent->children map."""
    seen: set[uuid.UUID] = set()
    stack = [root_id]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(children.get(current, []))
    return seen


async def _department_children_map(db: AsyncSession) -> dict[uuid.UUID | None, list[uuid.UUID]]:
    """parent_id -> [child dept ids], loaded once so callers can walk multiple
    subtrees without re-scanning `departments` per root."""
    rows = (await db.execute(select(Department.id, Department.parent_id))).all()
    children: dict[uuid.UUID | None, list[uuid.UUID]] = {}
    for dept_id, parent_id in rows:
        children.setdefault(parent_id, []).append(dept_id)
    return children


async def _department_subtree(db: AsyncSession, root_id: uuid.UUID) -> set[uuid.UUID]:
    """All department ids at or below `root_id`, walking parent_id downward."""
    children = await _department_children_map(db)
    return _subtree_from_children(children, root_id)


async def _report_subtree(db: AsyncSession, root_user_id: uuid.UUID) -> set[uuid.UUID]:
    """`root_user_id` plus everyone below them in the manager_id chain, excluding
    deactivated/deleted users from the returned set.

    The traversal graph is built from ALL users (active and inactive) so a
    deactivated intermediate manager does not sever the chain to their
    still-active reports beneath them — they act as pass-through, not as an
    exclusion boundary. Deactivation is filtered out of the *result set*, not
    the *edges*: every row also carries is_active/deleted_at so a user can be
    walked through while still being excluded from `seen`.
    """
    rows = (
        await db.execute(select(User.id, User.manager_id, User.is_active, User.deleted_at))
    ).all()
    reports: dict[uuid.UUID | None, list[uuid.UUID]] = {}
    live: dict[uuid.UUID, bool] = {}
    for user_id, manager_id, is_active, deleted_at in rows:
        reports.setdefault(manager_id, []).append(user_id)
        live[user_id] = bool(is_active) and deleted_at is None

    seen: set[uuid.UUID] = set()
    visited: set[uuid.UUID] = set()
    stack = [root_user_id]
    while stack:
        current = stack.pop()
        if current in visited:
            continue
        visited.add(current)
        # root_user_id is always included regardless of its own active flag —
        # resolve_scope always includes the viewer themselves (decision #9).
        if current == root_user_id or live.get(current, False):
            seen.add(current)
        stack.extend(reports.get(current, []))
    return seen


async def resolve_scope(db: AsyncSession, viewer: User) -> set[uuid.UUID] | None:
    """User ids `viewer` may inspect. None means unbounded (whole organisation).

    Precedence: full-scope role > department head > mid-level manager > self.
    Heads see down their department subtree, never sideways into peer
    departments (spec decision #5). Everyone can always see themselves
    (decision #9).
    """
    if viewer.role in _FULL_SCOPE_ROLES:
        return None

    headed = (
        await db.execute(select(Department.id).where(Department.head_id == viewer.id))
    ).scalars().all()
    if headed:
        children = await _department_children_map(db)
        dept_ids: set[uuid.UUID] = set()
        for dept_id in headed:
            dept_ids |= _subtree_from_children(children, dept_id)
        member_ids = (
            await db.execute(
                select(User.id).where(
                    User.department_id.in_(dept_ids),
                    User.is_active == True,  # noqa: E712 — matches org_tree/api.py:41 precedent
                    User.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        return set(member_ids) | {viewer.id}

    subtree = await _report_subtree(db, viewer.id)
    return subtree or {viewer.id}


async def activity_series(
    db: AsyncSession,
    user_ids: list[uuid.UUID],
    date_from: date,
    date_to: date,
) -> list[DayPoint]:
    """Weighted daily activity per user per category over [date_from, date_to].

    The INNER JOIN against activity_weights is load-bearing: an action with no
    weight row contributes nothing, which is how system-generated events
    (`*_auto`, `ai_created`) stay out without a blocklist.

    Days are bucketed in Asia/Tashkent (UTC+5), matching the repo-wide local
    time convention (notifications/policy.py, calendar/service.py). Bucketing
    by UTC day would misattribute local evening activity (~19:00-24:00) to
    the previous day, since `created_at` is stored in UTC. The same local-day
    expression is used for both the GROUP BY label and the range predicates
    so the grouping and the window agree.
    """
    if not user_ids:
        return []

    local_day = cast(AuditLog.created_at.op("AT TIME ZONE")("Asia/Tashkent"), Date).label("day")
    stmt = (
        select(
            AuditLog.user_id,
            local_day,
            ActivityWeight.category,
            func.sum(ActivityWeight.weight).label("score"),
            func.count().label("cnt"),
        )
        .join(ActivityWeight, ActivityWeight.action == AuditLog.action)
        .where(
            AuditLog.user_id.in_(user_ids),
            ActivityWeight.is_active.is_(True),
            local_day >= date_from,
            local_day <= date_to,
        )
        .group_by(AuditLog.user_id, local_day, ActivityWeight.category)
    )
    rows = (await db.execute(stmt)).all()
    return [
        DayPoint(user_id=r.user_id, day=r.day, score=int(r.score), count=int(r.cnt), category=r.category)
        for r in rows
    ]


def _attach_reports(member: StaffMember, by_manager: dict[uuid.UUID, list[User]], depth: int = 0) -> StaffMember:
    """Recursively hang a user's reports beneath them, depth-capped."""
    if depth >= MAX_CHAIN_DEPTH:
        return member
    member.reports = [
        _attach_reports(
            StaffMember(
                id=u.id, full_name=u.full_name, job_title=u.job_title,
                role=u.role.value if hasattr(u.role, "value") else str(u.role),
                avatar_key=u.avatar_key, is_dept_head=False,
            ),
            by_manager,
            depth + 1,
        )
        for u in by_manager.get(member.id, [])
    ]
    return member


async def build_hierarchy(db: AsyncSession, viewer: User) -> StaffTreeResponse:
    """Department tree with dept-level heads and their nested report chains.

    A department-level head is a member whose manager_id IS NULL — several per
    department are expected and supported.
    """
    scope = await resolve_scope(db, viewer)

    user_stmt = select(User).where(User.is_active.is_(True), User.deleted_at.is_(None))
    if scope is not None:
        user_stmt = user_stmt.where(User.id.in_(scope))
    users = (await db.execute(user_stmt)).scalars().all()

    depts = (await db.execute(select(Department))).scalars().all()
    dept_head_ids = {d.head_id for d in depts if d.head_id}

    by_dept: dict[uuid.UUID | None, list[User]] = {}
    by_manager: dict[uuid.UUID, list[User]] = {}
    visible_ids = {u.id for u in users}
    for u in users:
        by_dept.setdefault(u.department_id, []).append(u)
        # A manager outside the visible scope is treated as absent, so the
        # report surfaces as a top-level head rather than vanishing.
        if u.manager_id and u.manager_id in visible_ids:
            by_manager.setdefault(u.manager_id, []).append(u)

    nodes: dict[uuid.UUID, StaffDeptNode] = {}
    for d in depts:
        members = by_dept.get(d.id, [])
        heads = [
            _attach_reports(
                StaffMember(
                    id=u.id, full_name=u.full_name, job_title=u.job_title,
                    role=u.role.value if hasattr(u.role, "value") else str(u.role),
                    avatar_key=u.avatar_key, is_dept_head=u.id in dept_head_ids,
                ),
                by_manager,
            )
            for u in members
            if not (u.manager_id and u.manager_id in visible_ids)
        ]
        heads.sort(key=lambda m: (not m.is_dept_head, m.full_name))
        nodes[d.id] = StaffDeptNode(
            id=d.id, name=d.name, code=d.code, parent_id=d.parent_id,
            member_count=len(members), heads=heads,
        )

    roots: list[StaffDeptNode] = []
    for d in depts:
        node = nodes[d.id]
        parent = nodes.get(d.parent_id) if d.parent_id else None
        if parent is not None:
            parent.children.append(node)
        else:
            roots.append(node)

    def prune(node: StaffDeptNode) -> bool:
        """Drop branches with no visible people anywhere beneath them."""
        node.children = [c for c in node.children if prune(c)]
        return bool(node.heads) or bool(node.children)

    roots = [r for r in roots if prune(r)]
    roots.sort(key=lambda n: n.name)

    return StaffTreeResponse(scope="all" if scope is None else "department", roots=roots)
