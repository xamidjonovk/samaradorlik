"""AI agent rules — lightweight heuristic analysis.

Implements TASK_FLOW.md §14 rules without ML:
  - High-risk tasks: deadline < 24h AND status not IN_REVIEW/COMPLETED
  - Hidden blockers: active task with no comment/status change in N hours
  - Reassignment suggestions: user overloaded OR has repeated delays
  - Prioritized task list: deadline proximity → escalation level → priority

Thresholds are configurable at module level.  All functions return plain
dicts / dataclasses so the API layer can serialize via Pydantic models.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.blockers.models import Blocker, BlockerStatus
from app.domains.departments.models import Department
from app.domains.tasks.models import (
    Task,
    TaskAssignee,
    TaskFlag,
    TaskFlagType,
    TaskPriority,
    TaskStatus,
)
from app.domains.users.models import User
from app.shared.core.rbac import Role

# ---------------------------------------------------------------------------
# Configurable thresholds
# ---------------------------------------------------------------------------
HIGH_RISK_DEADLINE_HOURS: int = 24
"""Task is high-risk when deadline is within this many hours."""

HIDDEN_BLOCKER_INACTIVITY_HOURS: int = 48
"""Task with no comment/status change in this window and still active is a
potential hidden blocker."""

REASSIGNMENT_MAX_ACTIVE_TASKS: int = 5
"""Flag an executor for reassignment suggestion when they have ≥ this many
active (non-terminal) tasks at once."""

REASSIGNMENT_DELAY_COUNT: int = 2
"""Flag an executor when they have ≥ this many currently-active DELAYED
flags across their tasks."""

# Terminal statuses — excluded from active counts.
_TERMINAL = {TaskStatus.COMPLETED, TaskStatus.CANCELLED, TaskStatus.ARCHIVED}

# Statuses where a task is "actively being worked" (non-terminal, non-locked).
_ACTIVE = {
    TaskStatus.ASSIGNED,
    TaskStatus.IN_PROGRESS,
    TaskStatus.IN_REVIEW,
    TaskStatus.BLOCKED,
}

# Priority sort key (lower = higher priority in the prioritized list)
_PRIORITY_ORDER: dict[TaskPriority, int] = {
    TaskPriority.HIGH: 0,
    TaskPriority.MEDIUM: 1,
    TaskPriority.LOW: 2,
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# High-risk tasks
# ---------------------------------------------------------------------------

async def get_high_risk_tasks(
    db: AsyncSession,
    *,
    department_id: Optional[UUID] = None,
    user_id: Optional[UUID] = None,
) -> list[Task]:
    """Return tasks whose deadline is within HIGH_RISK_DEADLINE_HOURS and
    whose status is not IN_REVIEW or any terminal status.

    Optionally scoped to a department or a specific assignee.
    """
    cutoff = _utcnow() + timedelta(hours=HIGH_RISK_DEADLINE_HOURS)
    now = _utcnow()

    excluded_statuses = [TaskStatus.IN_REVIEW, *_TERMINAL]

    stmt = (
        select(Task)
        .options(
            selectinload(Task.assignees).selectinload(TaskAssignee.user),
            selectinload(Task.flags),
        )
        .where(
            Task.deadline.isnot(None),
            Task.deadline > now,
            Task.deadline <= cutoff,
            Task.status.notin_(excluded_statuses),
        )
        .order_by(Task.deadline.asc())
    )

    if department_id is not None:
        stmt = stmt.where(Task.department_id == department_id)

    if user_id is not None:
        stmt = stmt.join(TaskAssignee, TaskAssignee.task_id == Task.id).where(
            TaskAssignee.user_id == user_id
        )

    result = await db.execute(stmt)
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Hidden blockers
# ---------------------------------------------------------------------------

async def get_hidden_blockers(
    db: AsyncSession,
    *,
    department_id: Optional[UUID] = None,
    user_id: Optional[UUID] = None,
) -> list[Task]:
    """Return active tasks that may be silently stuck.

    A task is a candidate hidden blocker when:
      - Status is in _ACTIVE (not created/locked/terminal)
      - No open explicit Blocker record exists (those are already visible)
      - updated_at is older than HIDDEN_BLOCKER_INACTIVITY_HOURS

    The updated_at field reflects the last ORM-level change to the Task row
    (status changes, deadline changes, etc.).  If that hasn't moved in 48h
    the task is effectively invisible.
    """
    inactivity_cutoff = _utcnow() - timedelta(hours=HIDDEN_BLOCKER_INACTIVITY_HOURS)

    # Sub-query: task ids that already have an open blocker (already visible)
    open_blocker_task_ids = (
        select(Blocker.task_id).where(Blocker.status == BlockerStatus.OPEN)
    ).scalar_subquery()

    stmt = (
        select(Task)
        .options(
            selectinload(Task.assignees).selectinload(TaskAssignee.user),
            selectinload(Task.flags),
        )
        .where(
            Task.status.in_(list(_ACTIVE)),
            Task.updated_at < inactivity_cutoff,
            Task.id.notin_(open_blocker_task_ids),
        )
        .order_by(Task.updated_at.asc())
    )

    if department_id is not None:
        stmt = stmt.where(Task.department_id == department_id)

    if user_id is not None:
        stmt = stmt.join(TaskAssignee, TaskAssignee.task_id == Task.id).where(
            TaskAssignee.user_id == user_id
        )

    result = await db.execute(stmt)
    return list(result.scalars().all())


# ---------------------------------------------------------------------------
# Reassignment suggestions
# ---------------------------------------------------------------------------

async def get_reassignment_suggestions(
    db: AsyncSession,
    *,
    department_id: Optional[UUID] = None,
) -> list[dict]:
    """Return users who are candidates for workload reassignment.

    A user qualifies when:
      (a) They have ≥ REASSIGNMENT_MAX_ACTIVE_TASKS active (non-terminal) tasks, OR
      (b) They have ≥ REASSIGNMENT_DELAY_COUNT active DELAYED flags on their tasks.

    Returns a list of dicts with user info + reason + relevant task ids.
    """
    # Count active tasks per user
    active_count_q = (
        select(
            TaskAssignee.user_id,
            func.count(TaskAssignee.task_id).label("active_count"),
        )
        .join(Task, Task.id == TaskAssignee.task_id)
        .where(Task.status.in_(list(_ACTIVE)))
        .group_by(TaskAssignee.user_id)
    )
    if department_id is not None:
        active_count_q = active_count_q.join(
            User, User.id == TaskAssignee.user_id
        ).where(User.department_id == department_id)

    active_rows = (await db.execute(active_count_q)).all()
    active_by_user: dict[UUID, int] = {r.user_id: r.active_count for r in active_rows}

    # Count active DELAYED flags per user
    delay_count_q = (
        select(
            TaskAssignee.user_id,
            func.count(func.distinct(TaskFlag.task_id)).label("delay_count"),
        )
        .join(Task, Task.id == TaskAssignee.task_id)
        .join(TaskFlag, TaskFlag.task_id == Task.id)
        .where(
            Task.status.in_(list(_ACTIVE)),
            TaskFlag.flag_type == TaskFlagType.DELAYED,
            TaskFlag.resolved_at.is_(None),
        )
        .group_by(TaskAssignee.user_id)
    )
    if department_id is not None:
        delay_count_q = delay_count_q.join(
            User, User.id == TaskAssignee.user_id
        ).where(User.department_id == department_id)

    delay_rows = (await db.execute(delay_count_q)).all()
    delays_by_user: dict[UUID, int] = {r.user_id: r.delay_count for r in delay_rows}

    # Collect candidate user ids
    candidate_ids: set[UUID] = set()
    for uid, count in active_by_user.items():
        if count >= REASSIGNMENT_MAX_ACTIVE_TASKS:
            candidate_ids.add(uid)
    for uid, count in delays_by_user.items():
        if count >= REASSIGNMENT_DELAY_COUNT:
            candidate_ids.add(uid)

    if not candidate_ids:
        return []

    # Fetch user records for candidates
    user_stmt = select(User).where(User.id.in_(candidate_ids))
    users_result = await db.execute(user_stmt)
    users = {u.id: u for u in users_result.scalars().all()}

    # Fetch their active tasks for context
    tasks_stmt = (
        select(Task, TaskAssignee.user_id)
        .join(TaskAssignee, TaskAssignee.task_id == Task.id)
        .where(
            TaskAssignee.user_id.in_(candidate_ids),
            Task.status.in_(list(_ACTIVE)),
        )
        .options(selectinload(Task.flags))
    )
    tasks_result = await db.execute(tasks_stmt)
    tasks_by_user: dict[UUID, list[Task]] = {}
    for task, uid in tasks_result.all():
        tasks_by_user.setdefault(uid, []).append(task)

    suggestions = []
    for uid in candidate_ids:
        user = users.get(uid)
        if not user:
            continue

        reasons = []
        active_count = active_by_user.get(uid, 0)
        delay_count = delays_by_user.get(uid, 0)

        if active_count >= REASSIGNMENT_MAX_ACTIVE_TASKS:
            reasons.append(
                f"overloaded: {active_count} active tasks "
                f"(threshold {REASSIGNMENT_MAX_ACTIVE_TASKS})"
            )
        if delay_count >= REASSIGNMENT_DELAY_COUNT:
            reasons.append(
                f"repeated delays: {delay_count} delayed tasks "
                f"(threshold {REASSIGNMENT_DELAY_COUNT})"
            )

        user_tasks = tasks_by_user.get(uid, [])
        suggestions.append(
            {
                "user_id": uid,
                "username": user.username,
                "full_name": user.full_name,
                "department_id": user.department_id,
                "active_task_count": active_count,
                "delayed_task_count": delay_count,
                "reasons": reasons,
                "task_ids": [t.id for t in user_tasks],
            }
        )

    return sorted(suggestions, key=lambda s: s["delayed_task_count"] + s["active_task_count"], reverse=True)


# ---------------------------------------------------------------------------
# Prioritized task list
# ---------------------------------------------------------------------------

async def get_prioritized_tasks(
    db: AsyncSession,
    *,
    user_id: Optional[UUID] = None,
    department_id: Optional[UUID] = None,
) -> list[Task]:
    """Return active tasks sorted by:
      1. Deadline proximity (soonest first; tasks without deadline last)
      2. Escalation level (ESCALATED flag active → higher)
      3. Priority (HIGH > MEDIUM > LOW)

    Scoped to a specific user's assigned tasks or an entire department.
    """
    stmt = (
        select(Task)
        .options(
            selectinload(Task.assignees).selectinload(TaskAssignee.user),
            selectinload(Task.flags),
        )
        .where(Task.status.in_(list(_ACTIVE)))
    )

    if user_id is not None:
        stmt = stmt.join(TaskAssignee, TaskAssignee.task_id == Task.id).where(
            TaskAssignee.user_id == user_id
        )

    if department_id is not None:
        stmt = stmt.where(Task.department_id == department_id)

    result = await db.execute(stmt)
    tasks = list(result.scalars().all())

    def _sort_key(t: Task):
        # Escalated flag active?
        has_escalation = any(
            f.flag_type == TaskFlagType.ESCALATED and f.resolved_at is None
            for f in (t.flags or [])
        )
        # Deadline sort: no deadline → far future
        if t.deadline:
            deadline_sort = t.deadline.replace(tzinfo=timezone.utc) if t.deadline.tzinfo is None else t.deadline
        else:
            deadline_sort = datetime.max.replace(tzinfo=timezone.utc)

        return (
            deadline_sort,
            0 if has_escalation else 1,
            _PRIORITY_ORDER.get(t.priority, 99),
        )

    tasks.sort(key=_sort_key)
    return tasks


# ---------------------------------------------------------------------------
# Topshiriqlar kesimi (snapshot) — savol-javob uchun
#
# LLM ga oldindan tayyorlangan "chelaklar" emas, topshiriqlarning O'ZI beriladi:
# to'liq (chegaralangan) ro'yxat + aniq sanoqlar + bo'lim/ijrochi kesimlari.
# Shunda foydalanuvchi istalgan savolni bera oladi ("kimda eng ko'p ish bor",
# "falonchining topshiriqlari", "bloklanganlari bormi", "bugun nima qilay") —
# javob bir xil ma'lumotdan chiqadi.
# ---------------------------------------------------------------------------

QA_TASK_LIMIT: int = 60
"""Promptga tushadigan faol topshiriqlar soni.

Sanoqlar (counts) har doim aniq — SQL agregatidan. Chegara faqat ro'yxatga
tegishli; kesilganda kontekstda shu haqda ochiq yoziladi.
"""

QA_COMPLETED_LIMIT: int = 10
"""Oxirgi bajarilganlar ro'yxati chegarasi."""

QA_GROUP_LIMIT: int = 10
"""Bo'lim / ijrochi kesimidagi qatorlar soni."""

QA_URGENT_HOURS: int = 24
"""«Shoshilinch» oynasi (soat).

Dashboarddagi "Shoshilinch" ustuni bilan bir xil qoida: muddati hali
o'tmagan, lekin keyingi 24 soat ichida tugaydigan faol topshiriqlar — ovozli
javob ekrandagi raqam bilan mos kelishi uchun ta'rif aynan ko'chirilgan.
"""

QA_UPCOMING_DAYS: int = 7
"""Yaqinlashayotgan muddat oynasi (kun)."""

QA_COMPLETED_WINDOW_DAYS: int = 30
"""Bajarilganlar statistikasi oynasi (kun)."""

_STATUS_UZ: dict[TaskStatus, str] = {
    TaskStatus.CREATED: "yaratilgan",
    TaskStatus.LOCKED: "bog'liq (kutilmoqda)",
    TaskStatus.ASSIGNED: "belgilangan",
    TaskStatus.IN_PROGRESS: "bajarilmoqda",
    TaskStatus.BLOCKED: "bloklangan",
    TaskStatus.IN_REVIEW: "tekshiruvda",
    TaskStatus.COMPLETED: "bajarilgan",
    TaskStatus.CANCELLED: "bekor qilingan",
    TaskStatus.ARCHIVED: "arxivlangan",
}

_PRIORITY_UZ: dict[TaskPriority, str] = {
    TaskPriority.HIGH: "yuqori",
    TaskPriority.MEDIUM: "o'rta",
    TaskPriority.LOW: "past",
}

_FLAG_UZ: dict[TaskFlagType, str] = {
    TaskFlagType.DELAYED: "kechikkan",
    TaskFlagType.BLOCKED: "bloklangan",
    TaskFlagType.ESCALATED: "eskalatsiya qilingan",
    TaskFlagType.IRRELEVANT_RESPONSE: "javobi mos emas",
    TaskFlagType.AT_RISK_UNSTARTED: "boshlanmagan, xavf ostida",
}


def _qa_scope(user: User):
    """Foydalanuvchi ko'ra oladigan topshiriqlar filtri (None — cheklovsiz).

    tasks.api.list_tasks bilan bir xil qoida: Rahbar / Super-admin hammasini,
    bo'lim boshlig'i o'z bo'limi + o'zinikini, qolganlar faqat o'zi yaratgan
    yoki o'ziga belgilangan topshiriqlarni ko'radi.
    """
    # correlate(None): kesim so'rovlarining ba'zilari TaskAssignee ni tashqi
    # so'rovda JOIN qiladi — avto-korrelyatsiya bo'lsa ichki select tashqi
    # qatorga bog'lanib, filtr ma'nosini o'zgartirib yuborardi.
    assigned_ids = (
        select(TaskAssignee.task_id)
        .where(TaskAssignee.user_id == user.id)
        .correlate(None)
    )
    mine = or_(Task.creator_id == user.id, Task.id.in_(assigned_ids))
    if user.role in (Role.RAHBAR, Role.SUPER_ADMIN):
        return None
    if user.role == Role.BOLIM_BOSHLIGHI and user.department_id is not None:
        return or_(mine, Task.department_id == user.department_id)
    return mine


def _qa_scope_label(user: User) -> str:
    if user.role in (Role.RAHBAR, Role.SUPER_ADMIN):
        return "butun tashkilot bo'yicha"
    if user.role == Role.BOLIM_BOSHLIGHI and user.department_id is not None:
        return "o'z bo'limi va o'zining topshiriqlari bo'yicha"
    return "faqat o'zi yaratgan yoki o'ziga belgilangan topshiriqlar bo'yicha"


def _active_flag_task_ids(*flag_types: TaskFlagType):
    """Ochiq (hal qilinmagan) belgiga ega topshiriq id lari."""
    return (
        select(TaskFlag.task_id)
        .where(TaskFlag.flag_type.in_(flag_types), TaskFlag.resolved_at.is_(None))
        .correlate(None)
    )


def _assignee_names(task: Task) -> list[str]:
    names = []
    for a in task.assignees or []:
        user = getattr(a, "user", None)
        if user is not None and user.full_name:
            names.append(user.full_name)
    return names


def _humanize_deadline(deadline: datetime | None, now: datetime) -> str:
    """"3 kun qoldi" / "5 soat qoldi" / "4 kun kechikkan" / "muddatsiz"."""
    if deadline is None:
        return "muddatsiz"
    seconds = (deadline - now).total_seconds()
    if seconds >= 0:
        if seconds < 3600:
            return f"{int(seconds // 60)} daqiqa qoldi"
        if seconds < 86400:
            return f"{int(seconds // 3600)} soat qoldi"
        return f"{int(seconds // 86400)} kun qoldi"
    late = -seconds
    if late < 3600:
        return "muddati hozirgina tugadi"
    if late < 86400:
        return f"{int(late // 3600)} soat kechikkan"
    return f"{int(late // 86400)} kun kechikkan"


def _buckets(deadline: datetime | None, now: datetime) -> list[str]:
    """Qator qaysi toifalarga tushishini yozib qo'yadi.

    LLM savoldagi so'zni ("shoshilinch", "kechikkan", "muddatsiz") shu
    yorliqlar bilan to'g'ridan-to'g'ri solishtira oladi.
    """
    if deadline is None:
        return ["muddatsiz"]
    seconds = (deadline - now).total_seconds()
    if seconds < 0:
        return ["muddati o'tgan"]
    out = []
    if seconds <= QA_URGENT_HOURS * 3600:
        out.append("shoshilinch")
    if seconds <= QA_UPCOMING_DAYS * 86400:
        out.append("shu hafta")
    return out or ["keyinroq"]


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _task_row(task: Task, now: datetime) -> dict:
    """Bitta topshiriqning prompt uchun ixcham, lekin to'liq ko'rinishi."""
    deadline = _aware(task.deadline)
    completed_at = _aware(task.completed_at)
    flags = [
        _FLAG_UZ.get(f.flag_type, f.flag_type.value)
        for f in (task.flags or [])
        if f.resolved_at is None
    ]
    creator = getattr(task, "creator", None)
    return {
        "title": task.title,
        "status": _STATUS_UZ.get(task.status, task.status.value),
        "priority": _PRIORITY_UZ.get(task.priority, task.priority.value),
        "deadline": deadline.strftime("%Y-%m-%d") if deadline else None,
        "deadline_human": _humanize_deadline(deadline, now),
        "buckets": _buckets(deadline, now),
        "department": task.department.name if task.department else None,
        "assignees": _assignee_names(task),
        "creator": creator.full_name if creator is not None else None,
        "source": task.source.name if task.source is not None else None,
        "flags": flags,
        "completed_at": completed_at.strftime("%Y-%m-%d") if completed_at else None,
    }


def _qa_task_query(scope):
    stmt = select(Task).options(
        selectinload(Task.assignees).selectinload(TaskAssignee.user),
        selectinload(Task.department),
        selectinload(Task.flags),
        selectinload(Task.creator),
        selectinload(Task.source),
    )
    if scope is not None:
        stmt = stmt.where(scope)
    return stmt


async def _qa_count(db: AsyncSession, scope, *conditions) -> int:
    stmt = select(func.count(func.distinct(Task.id))).select_from(Task).where(*conditions)
    if scope is not None:
        stmt = stmt.where(scope)
    return int((await db.execute(stmt)).scalar() or 0)


async def _grouped_counts(db: AsyncSession, scope, label_col, join_clauses, *conditions):
    """`label -> soni` kesimi (bo'lim yoki ijrochi bo'yicha)."""
    stmt = select(label_col, func.count(func.distinct(Task.id))).select_from(Task)
    for target, onclause in join_clauses:
        stmt = stmt.join(target, onclause)
    stmt = stmt.where(*conditions).group_by(label_col)
    if scope is not None:
        stmt = stmt.where(scope)
    return {name: count for name, count in (await db.execute(stmt)).all()}


async def get_task_snapshot(db: AsyncSession, *, user: User) -> dict:
    """Foydalanuvchi ko'lamidagi topshiriqlar holatini yig'ib beradi."""
    now = _utcnow()
    scope = _qa_scope(user)
    active = Task.status.notin_(list(_TERMINAL))

    urgent_end = now + timedelta(hours=QA_URGENT_HOURS)
    day_end = now + timedelta(days=1)
    week_end = now + timedelta(days=QA_UPCOMING_DAYS)
    completed_from = now - timedelta(days=QA_COMPLETED_WINDOW_DAYS)

    overdue_cond = and_(active, Task.deadline.isnot(None), Task.deadline < now)
    urgent_cond = and_(
        active, Task.deadline.isnot(None), Task.deadline > now, Task.deadline <= urgent_end
    )

    counts: dict = {
        "active_total": await _qa_count(db, scope, active),
        "urgent": await _qa_count(db, scope, urgent_cond),
        "overdue": await _qa_count(db, scope, overdue_cond),
        "due_today": await _qa_count(
            db, scope, active, Task.deadline >= now, Task.deadline < day_end
        ),
        "due_week": await _qa_count(
            db, scope, active, Task.deadline >= now, Task.deadline <= week_end
        ),
        "no_deadline": await _qa_count(db, scope, active, Task.deadline.is_(None)),
        "completed_recent": await _qa_count(
            db,
            scope,
            Task.status == TaskStatus.COMPLETED,
            Task.completed_at.isnot(None),
            Task.completed_at >= completed_from,
        ),
    }

    # Ochiq belgilar — dashboarddagi "Kechikkan"/"Bloklangan" ustunlari aynan
    # shular bo'yicha to'ladi (muddat bo'yicha emas).
    for flag_type, key in (
        (TaskFlagType.DELAYED, "flag_delayed"),
        (TaskFlagType.BLOCKED, "flag_blocked"),
        (TaskFlagType.ESCALATED, "flag_escalated"),
    ):
        counts[key] = await _qa_count(
            db, scope, active, Task.id.in_(_active_flag_task_ids(flag_type))
        )

    status_stmt = select(Task.status, func.count(Task.id)).where(active).group_by(Task.status)
    priority_stmt = select(Task.priority, func.count(Task.id)).where(active).group_by(Task.priority)
    if scope is not None:
        status_stmt = status_stmt.where(scope)
        priority_stmt = priority_stmt.where(scope)
    counts["by_status"] = {
        _STATUS_UZ.get(s, s.value): c for s, c in (await db.execute(status_stmt)).all()
    }
    counts["by_priority"] = {
        _PRIORITY_UZ.get(p, p.value): c for p, c in (await db.execute(priority_stmt)).all()
    }

    # Bo'lim va ijrochi kesimi — faol va kechikkan sonlari bilan
    dept_join = [(Department, Department.id == Task.department_id)]
    dept_active = await _grouped_counts(db, scope, Department.name, dept_join, active)
    dept_overdue = await _grouped_counts(db, scope, Department.name, dept_join, overdue_cond)

    assignee_join = [
        (TaskAssignee, TaskAssignee.task_id == Task.id),
        (User, User.id == TaskAssignee.user_id),
    ]
    user_active = await _grouped_counts(db, scope, User.full_name, assignee_join, active)
    user_overdue = await _grouped_counts(db, scope, User.full_name, assignee_join, overdue_cond)

    def _merge(active_map: dict, overdue_map: dict) -> list[dict]:
        rows = [
            {"name": name, "active": count, "overdue": overdue_map.get(name, 0)}
            for name, count in active_map.items()
        ]
        rows.sort(key=lambda r: (r["overdue"], r["active"]), reverse=True)
        return rows[:QA_GROUP_LIMIT]

    # Faol topshiriqlarning o'zi — muddati yaqinlari birinchi
    task_rows = (
        await db.execute(
            _qa_task_query(scope)
            .where(active)
            .order_by(Task.deadline.asc().nullslast())
            .limit(QA_TASK_LIMIT)
        )
    ).scalars().all()

    completed_rows = (
        await db.execute(
            _qa_task_query(scope)
            .where(
                Task.status == TaskStatus.COMPLETED,
                Task.completed_at.isnot(None),
                Task.completed_at >= completed_from,
            )
            .order_by(Task.completed_at.desc())
            .limit(QA_COMPLETED_LIMIT)
        )
    ).scalars().all()

    return {
        "now": now.strftime("%Y-%m-%d %H:%M"),
        "scope_label": _qa_scope_label(user),
        "user_full_name": user.full_name,
        "counts": counts,
        "tasks": [_task_row(t, now) for t in task_rows],
        "tasks_truncated": counts["active_total"] > len(task_rows),
        "recent_completed": [_task_row(t, now) for t in completed_rows],
        "by_department": _merge(dept_active, dept_overdue),
        "by_assignee": _merge(user_active, user_overdue),
    }


# ---------------------------------------------------------------------------
# Snapshot → LLM o'qiydigan matn
# ---------------------------------------------------------------------------

def _render_task_lines(rows: list[dict]) -> str:
    if not rows:
        return "  (yo'q)"
    out = []
    for r in rows:
        parts = [f"  - {r['title']}"]
        parts.append(f"holat: {r['status']}")
        parts.append(f"ustuvorlik: {r['priority']}")
        parts.append(
            f"muddat: {r['deadline']} ({r['deadline_human']})"
            if r["deadline"]
            else "muddat: yo'q"
        )
        if r.get("buckets"):
            parts.append("toifa: " + ", ".join(r["buckets"]))
        if r.get("department"):
            parts.append(f"bo'lim: {r['department']}")
        if r.get("assignees"):
            parts.append("ijrochi: " + ", ".join(r["assignees"]))
        if r.get("creator"):
            parts.append(f"yaratgan: {r['creator']}")
        if r.get("source"):
            parts.append(f"manba: {r['source']}")
        if r.get("flags"):
            parts.append("belgilar: " + ", ".join(r["flags"]))
        if r.get("completed_at"):
            parts.append(f"bajarilgan: {r['completed_at']}")
        out.append(" | ".join(parts))
    return "\n".join(out)


def _render_groups(rows: list[dict]) -> str:
    if not rows:
        return "  (yo'q)"
    return "\n".join(
        f"  - {r['name']}: faol {r['active']} ta, muddati o'tgan {r['overdue']} ta"
        for r in rows
    )


def render_task_context(snapshot: dict) -> str:
    """Snapshotni LLM o'qiydigan ixcham o'zbekcha matnga aylantiradi."""
    c = snapshot["counts"]
    by_status = ", ".join(f"{k}: {v}" for k, v in c["by_status"].items()) or "yo'q"
    by_priority = ", ".join(f"{k}: {v}" for k, v in c["by_priority"].items()) or "yo'q"
    tasks = snapshot["tasks"]
    note = (
        f" (jami {c['active_total']} tadan birinchi {len(tasks)} tasi)"
        if snapshot.get("tasks_truncated")
        else ""
    )
    return f"""Hozirgi vaqt: {snapshot['now']}
So'rovchi: {snapshot['user_full_name']}
Ma'lumot ko'lami: {snapshot['scope_label']}

=== UMUMIY SANOQLAR ===
Faol topshiriqlar: {c['active_total']}
Shoshilinch (muddati {QA_URGENT_HOURS} soat ichida tugaydi): {c['urgent']}
Muddati o'tgan (hali yopilmagan): {c['overdue']}
Bugun muddati tugaydiganlar: {c['due_today']}
Yaqin {QA_UPCOMING_DAYS} kunda muddati tugaydiganlar: {c['due_week']}
Muddati belgilanmaganlar: {c['no_deadline']}
"Kechikkan" belgisi qo'yilganlar: {c['flag_delayed']}
"Bloklangan" belgisi qo'yilganlar: {c['flag_blocked']}
Eskalatsiya qilinganlar: {c['flag_escalated']}
Oxirgi {QA_COMPLETED_WINDOW_DAYS} kunda bajarilganlar: {c['completed_recent']}
Holat kesimi: {by_status}
Ustuvorlik kesimi: {by_priority}

=== BO'LIMLAR KESIMI ===
{_render_groups(snapshot['by_department'])}

=== IJROCHILAR KESIMI ===
{_render_groups(snapshot['by_assignee'])}

=== FAOL TOPSHIRIQLAR RO'YXATI{note} ===
{_render_task_lines(tasks)}

=== OXIRGI BAJARILGANLAR ===
{_render_task_lines(snapshot['recent_completed'])}"""
