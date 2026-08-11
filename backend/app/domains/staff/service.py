"""Staff monitoring — hierarchy resolution and weighted activity aggregation.

Business logic lives here; api.py stays a thin transport layer.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.models import AuditLog
from app.domains.departments.models import Department
from app.domains.staff.models import ActivityWeight
from app.domains.staff.schemas import (
    StaffDeptNode,
    StaffInactiveLogin,
    StaffInactiveLoginsResponse,
    StaffMember,
    StaffRankedDept,
    StaffRankedUser,
    StaffSummaryResponse,
    StaffSummaryTotals,
    StaffTreeResponse,
)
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


async def reporting_scope(db: AsyncSession, viewer: User) -> set[uuid.UUID] | None:
    """O'zi, manager daraxti va bir bo'limdagi past darajalar.

    Reyting bo'limi bo'limdoshlarni emas, aynan reporting-line'ni ko'rsatadi.
    """
    if viewer.role == Role.SUPER_ADMIN:
        return None
    visible = await _report_subtree(db, viewer.id)
    if viewer.department_id is not None:
        dept_ids = await _department_subtree(db, viewer.department_id)
        lower_level_members = (
            await db.execute(
                select(User.id).where(
                    User.department_id.in_(dept_ids),
                    User.level > viewer.level,
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
            )
        ).scalars().all()
        visible.update(lower_level_members)
    return visible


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


async def build_summary(
    db: AsyncSession,
    viewer: User,
    date_from: date,
    date_to: date,
    limit: int = 5,
) -> StaffSummaryResponse:
    """Headline counters plus top/low user and department rankings.

    Everything is bounded by resolve_scope(), so a department head sees their
    own people ranked and never peers in sibling departments.

    Silent users (no weighted action in the window) are counted in
    `inactive_staff` but kept OUT of `low_users`. A zero row usually means
    leave, onboarding, or a role that produces no audited actions — ranking
    them as the "worst" performers would read as a judgement the data does
    not support. The same rule applies to departments with no activity.
    """
    scope = await resolve_scope(db, viewer)

    user_stmt = select(User).where(User.is_active.is_(True), User.deleted_at.is_(None))
    if scope is not None:
        user_stmt = user_stmt.where(User.id.in_(scope))
    users = (await db.execute(user_stmt)).scalars().all()

    depts = (await db.execute(select(Department))).scalars().all()
    dept_by_id = {d.id: d for d in depts}

    points = await activity_series(db, [u.id for u in users], date_from, date_to)

    # Fold per user: totals plus a day->score map for the sparkline.
    per_user: dict[uuid.UUID, dict[date, int]] = {}
    per_user_count: dict[uuid.UUID, int] = {}
    for p in points:
        per_user.setdefault(p.user_id, {})
        per_user[p.user_id][p.day] = per_user[p.user_id].get(p.day, 0) + p.score
        per_user_count[p.user_id] = per_user_count.get(p.user_id, 0) + p.count

    span = [date_from + timedelta(days=i) for i in range((date_to - date_from).days + 1)]

    def _trend(by_day: dict[date, int]) -> list[int]:
        return [by_day.get(d, 0) for d in span]

    ranked_users: list[StaffRankedUser] = []
    for u in users:
        by_day = per_user.get(u.id, {})
        dept = dept_by_id.get(u.department_id) if u.department_id else None
        ranked_users.append(
            StaffRankedUser(
                id=u.id,
                full_name=u.full_name,
                job_title=u.job_title,
                department_id=u.department_id,
                department_name=dept.name if dept else None,
                avatar_key=u.avatar_key,
                avatar_url=f"/api/v1/users/{u.id}/avatar" if u.avatar_key else None,
                score=sum(by_day.values()),
                count=per_user_count.get(u.id, 0),
                active_days=len([v for v in by_day.values() if v > 0]),
                trend=_trend(by_day),
            )
        )

    # Department rollup over the full subtree, so a parent absorbs its children.
    children = await _department_children_map(db)
    members_by_dept: dict[uuid.UUID, list[StaffRankedUser]] = {}
    for ru in ranked_users:
        if ru.department_id:
            members_by_dept.setdefault(ru.department_id, []).append(ru)

    ranked_depts: list[StaffRankedDept] = []
    for d in depts:
        subtree = _subtree_from_children(children, d.id)
        members = [m for did in subtree for m in members_by_dept.get(did, [])]
        if not members:
            continue
        by_day: dict[date, int] = {}
        for m in members:
            for day, value in zip(span, m.trend):
                if value:
                    by_day[day] = by_day.get(day, 0) + value
        score = sum(by_day.values())
        ranked_depts.append(
            StaffRankedDept(
                id=d.id,
                name=d.name,
                code=d.code,
                member_count=len(members),
                score=score,
                avg_score=round(score / len(members), 1),
                active_days=len([v for v in by_day.values() if v > 0]),
                trend=_trend(by_day),
            )
        )

    active_users = [r for r in ranked_users if r.score > 0]
    total_score = sum(r.score for r in ranked_users)

    totals = StaffSummaryTotals(
        total_staff=len(ranked_users),
        active_staff=len(active_users),
        inactive_staff=len(ranked_users) - len(active_users),
        total_departments=len(ranked_depts),
        total_score=total_score,
        total_actions=sum(r.count for r in ranked_users),
        avg_score_per_staff=round(total_score / len(ranked_users), 1) if ranked_users else 0.0,
    )

    by_score_desc = sorted(active_users, key=lambda r: (-r.score, r.full_name))
    active_depts = [d for d in ranked_depts if d.score > 0]
    # avg_score first so a large unit does not outrank a small one on headcount
    # alone, then total score as the tie-break — without it two departments with
    # the same average land in name order and the busier one can rank lower.
    depts_desc = sorted(active_depts, key=lambda d: (-d.avg_score, -d.score, d.name))

    def _tail(ranked: list, top_len: int) -> list:
        """Weakest-first tail that never repeats a row already in the top list.

        With fewer rows than 2*limit the lists would otherwise overlap and the
        same person would render as both best and worst performer.
        """
        return list(reversed(ranked[top_len:]))[:limit]

    top_users = by_score_desc[:limit]
    top_depts = depts_desc[:limit]

    return StaffSummaryResponse(
        scope="all" if scope is None else "department",
        date_from=date_from,
        date_to=date_to,
        totals=totals,
        top_users=top_users,
        low_users=_tail(by_score_desc, len(top_users)),
        top_departments=top_depts,
        low_departments=_tail(depts_desc, len(top_depts)),
    )


async def inactive_logins(
    db: AsyncSession,
    viewer: User,
    *,
    min_days: int = 0,
    limit: int = 50,
) -> StaffInactiveLoginsResponse:
    """Tizimga eng uzoq vaqtdan beri kirmagan xodimlar, tepadan pastga.

    Faollik ballaridan (`activity_series`) ALOHIDA o'lchov: xodim topshiriq
    bajarmasligi mumkin, lekin tizimga umuman kirmasligi — boshqa muammo,
    va uni birinchi navbatda ko'rish kerak.

    `User.last_login_at` — parol bilan kirish, refresh va Telegram orqali
    kirishda yangilanadi (`auth/api.py`, `telegram/api.py`), ya'ni «tizimdan
    foydalanmayapti» degani.

    Tartib: umuman kirmaganlar birinchi, keyin oxirgi kirgan vaqti bo'yicha
    eng eskidan yangisiga. Ko'rish doirasi `resolve_scope` bilan chegaralanadi
    — bo'lim boshlig'i yon bo'limdagi xodimni bu yerda ham ko'rmaydi.
    """
    scope = await resolve_scope(db, viewer)

    stmt = select(User).where(User.is_active.is_(True), User.deleted_at.is_(None))
    if scope is not None:
        stmt = stmt.where(User.id.in_(scope))
    users = (await db.execute(stmt)).scalars().all()

    depts = (await db.execute(select(Department))).scalars().all()
    dept_by_id = {d.id: d for d in depts}

    now = datetime.now(timezone.utc)
    rows: list[StaffInactiveLogin] = []
    for u in users:
        if u.last_login_at is None:
            days: int | None = None
        else:
            last = u.last_login_at
            if last.tzinfo is None:
                # Eski qatorlar naive UTC bo'lib yozilgan — solishtirishdan
                # oldin bir xil ko'rinishga keltiriladi.
                last = last.replace(tzinfo=timezone.utc)
            days = max(0, (now - last).days)
            if days < min_days:
                continue
        dept = dept_by_id.get(u.department_id) if u.department_id else None
        rows.append(
            StaffInactiveLogin(
                id=u.id,
                full_name=u.full_name,
                job_title=u.job_title,
                role=u.role.value if hasattr(u.role, "value") else str(u.role),
                phone=u.phone,
                department_id=u.department_id,
                department_name=dept.name if dept else None,
                avatar_key=u.avatar_key,
                avatar_url=f"/api/v1/users/{u.id}/avatar" if u.avatar_key else None,
                last_login_at=u.last_login_at,
                days_since=days,
            )
        )

    # `None` = hech qachon kirmagan → eng tepada.
    rows.sort(key=lambda r: (0 if r.days_since is None else 1, -(r.days_since or 0)))

    return StaffInactiveLoginsResponse(
        scope="all" if scope is None else "department",
        min_days=min_days,
        total=len(rows),
        items=rows[:limit],
    )


def _to_staff_member(u: User, *, is_dept_head: bool) -> StaffMember:
    """Project a User row onto the API shape.

    avatar_url points at the API stream proxy rather than a presigned MinIO
    URL, mirroring users/schemas.py UserOut.from_user(): minio:9000 is
    internal-only and unreachable from the browser.
    """
    return StaffMember(
        id=u.id,
        full_name=u.full_name,
        job_title=u.job_title,
        role=u.role.value if hasattr(u.role, "value") else str(u.role),
        avatar_key=u.avatar_key,
        avatar_url=f"/api/v1/users/{u.id}/avatar" if u.avatar_key else None,
        is_dept_head=is_dept_head,
    )


def _attach_reports(member: StaffMember, by_manager: dict[uuid.UUID, list[User]], depth: int = 0) -> StaffMember:
    """Recursively hang a user's reports beneath them, depth-capped."""
    if depth >= MAX_CHAIN_DEPTH:
        return member
    member.reports = [
        _attach_reports(
            _to_staff_member(u, is_dept_head=False),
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
                _to_staff_member(u, is_dept_head=u.id in dept_head_ids),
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


# ---------------------------------------------------------------------------
# Per-member task stats (Xodimlar nazorati — har bir xodim tagidagi holat)
# ---------------------------------------------------------------------------

async def member_task_stats(
    db: AsyncSession, user_ids: list[uuid.UUID]
) -> list["MemberTaskStats"]:
    """Topshiriq holati — bir necha xodim uchun bitta so'rovda.

    Nega alohida endpoint: daraxtdagi har bir xodim uchun `/users/{id}/performance`
    chaqirilsa, 40 xodimli bo'limda 40 ta so'rov ketardi. Bu yerda hammasi
    ikkita `GROUP BY` bilan olinadi.

    Ta'riflar `users/api._build_performance` dan ko'chirildi, o'ylab topilmadi —
    ikki ekranda bir xil xodim uchun ikki xil son chiqishi mumkin bo'lmasin.
    Farqi bittagina: bekor qilingan va arxivlangan topshiriqlar `total` ga
    kirmaydi, chunki «bajarilmagan» ustuni ularni ham sanasa, hech qachon
    nolga tushmaydigan qarz ko'rinardi.
    """
    from app.domains.staff.schemas import MemberTaskStats
    from app.domains.tasks.models import (
        Task,
        TaskAssignee,
        TaskFlag,
        TaskFlagType,
        TaskStatus,
    )

    if not user_ids:
        return []

    closed = (TaskStatus.CANCELLED, TaskStatus.ARCHIVED)

    # 1) Holat bo'yicha kesim
    rows = (
        await db.execute(
            select(
                TaskAssignee.user_id,
                TaskAssignee.status,
                func.count().label("n"),
            )
            .join(Task, Task.id == TaskAssignee.task_id)
            .where(
                TaskAssignee.user_id.in_(user_ids),
                Task.status.not_in(closed),
            )
            .group_by(TaskAssignee.user_id, TaskAssignee.status)
        )
    ).all()

    acc: dict[uuid.UUID, dict[str, int]] = {
        uid: {
            "total": 0,
            "completed": 0,
            "in_progress": 0,
            "in_review": 0,
            "overdue": 0,
        }
        for uid in user_ids
    }
    for uid, status, n in rows:
        bucket = acc.setdefault(
            uid,
            {"total": 0, "completed": 0, "in_progress": 0, "in_review": 0, "overdue": 0},
        )
        bucket["total"] += n
        if status == TaskStatus.COMPLETED:
            bucket["completed"] += n
        elif status == TaskStatus.IN_PROGRESS:
            bucket["in_progress"] += n
        elif status == TaskStatus.IN_REVIEW:
            bucket["in_review"] += n

    # 2) Kechikkanlar — yopilmagan DELAYED bayrog'i bo'yicha, `_build_performance`
    #    dagi aynan o'sha shart.
    overdue_rows = (
        await db.execute(
            select(
                TaskAssignee.user_id,
                func.count(TaskAssignee.id.distinct()).label("n"),
            )
            .join(TaskFlag, TaskFlag.task_id == TaskAssignee.task_id)
            .join(Task, Task.id == TaskAssignee.task_id)
            .where(
                TaskAssignee.user_id.in_(user_ids),
                TaskFlag.flag_type == TaskFlagType.DELAYED,
                TaskFlag.resolved_at.is_(None),
                Task.status.not_in(closed),
            )
            .group_by(TaskAssignee.user_id)
        )
    ).all()
    for uid, n in overdue_rows:
        if uid in acc:
            acc[uid]["overdue"] = n

    return [
        MemberTaskStats(
            user_id=uid,
            total=v["total"],
            completed=v["completed"],
            open=max(0, v["total"] - v["completed"]),
            in_progress=v["in_progress"],
            in_review=v["in_review"],
            overdue=v["overdue"],
        )
        for uid, v in acc.items()
    ]
