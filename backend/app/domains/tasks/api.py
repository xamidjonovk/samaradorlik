import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from urllib.parse import quote
from sqlalchemy import Integer, and_, case, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user, require_permission
from app.domains.dashboard_files import service as dashboard_files_service
from app.domains.tasks.events import (
    publish_task_cancelled,
    publish_task_comment_created,
    publish_task_comment_deleted,
    publish_task_comment_updated,
    publish_task_created,
    publish_task_response_created,
    publish_task_status_changed,
)
from app.domains.tasks.models import (
    EffortRange,
    ExecutorRemovalRequest,
    ExecutorRemovalRequestStatus,
    GranteeType,
    effort_upper_bound_hours,
    RelevanceStatus,
    STATUS_TRANSITIONS,
    Task,
    TaskApproval,
    TaskApprovalDecision,
    TaskAssignee,
    TaskComment,
    TaskDependency,
    TaskFile,
    TaskFlag,
    TaskFlagType,
    TaskFormField,
    TaskFormFieldValue,
    TaskHistoryGrant,
    TaskResponse,
    TaskPriority,
    TaskStatus,
    TaskSupervisor,
    TaskType,
)
from app.domains.tasks import aggregation as aggregation_svc
from app.domains.tasks import overdue as overdue_svc
from app.domains.tasks import approvals as approval_svc
from app.domains.tasks import dependencies as dependency_svc
from app.domains.tasks import flags as flag_svc
from app.domains.tasks import removal_requests as removal_svc
from app.shared import task_flow
from app.domains.tasks.schemas import (
    AssigneeStatusUpdate,
    AssigneesUpdate,
    AuthorRef,
    ExecutorRemovalDecision,
    ExecutorRemovalRequestCreate,
    ExecutorRemovalRequestOut,
    FieldValueCreate,
    TaskAncestorOut,
    TaskApprovalAction,
    TaskApprovalOut,
    TaskCancelRequest,
    TaskCascadePreviewItem,
    TaskChildOut,
    TaskCreate,
    TaskDescendantOut,
    DescendantTaskResponseOut,
    SubTaskRef,
    TaskCommentCreate,
    TaskCommentListOut,
    TaskCommentOut,
    TaskCommentUpdate,
    TaskFileOut,
    TaskFormFieldOut,
    TaskResponseCreate,
    TaskResponseOut,
    TaskHistoryCanViewOut,
    TaskHistoryEntryOut,
    TaskHistoryGrantCreate,
    TaskHistoryGrantOut,
    TaskListFilter,  # noqa: F401  — kept exported for downstream importers
    LastRejectionOut,
    TaskOut,
    TaskReviewOut,
    TaskReviewSubmit,
    TaskStatusUpdate,
    SupervisorsUpdate,
    TaskUpdate,
    VoiceTaskDraftOut,
    WorkloadCheckOut,
    WorkloadWarning,
)
from app.domains.users.models import User
from app.shared.core.config import settings
from app.shared.core.rbac import Permission, Role
from app.shared.db.session import get_db
from app.shared.notifications import (
    NotificationEvent,
    latest_send_log_per_user,
    publisher as notifier,
)
from app.shared.storage import (
    MAX_UPLOAD_BYTES,
    delete_object,
    get_object_stream,
    put_object,
)
from app.domains.virtual_office import gemini as vo_gemini


TASK_ASSIGNED_EVENT = "task.assigned"
_QUICK_MAX_FILES = 10
_QUICK_MAX_FILES_WITH_AUDIO = 9
_QUICK_MAX_TOTAL_BYTES = 28 * 1024 * 1024
_QUICK_TYPED_NOTE_PREFIX = "Yozma izoh:\n"
_QUICK_FALLBACK_IN_PROGRESS = "quick_voice_delivery_fallback_in_progress"
_QUICK_FALLBACK_COMPLETE = "quick_voice_delivery_fallback_complete"

# NotificationType.value mirrors — kept inline so tasks.api stays free of
# app.domains.notifications imports (drained per projects-w7c).
_NOTIF_TASK_ASSIGNED = "task_assigned"
_NOTIF_TASK_CANCELLED = "task_cancelled"
_NOTIF_TASK_STATUS_CHANGED = "task_status_changed"
_NOTIF_APPROVAL_LEVEL_DECIDED = "approval_level_decided"
_NOTIF_APPROVAL_REJECTED = "approval_rejected"
_NOTIF_TASK_RESPONSE_CREATED = "task_response_created"
_NOTIF_NEW_COMMENT = "new_comment"
# samaradorlik-hpj: review wizard + estimate watchdog.
_NOTIF_TASK_ESTIMATE_EXCEEDS_DEADLINE = "task_estimate_exceeds_deadline"

TASK_RESPONSE_CREATED_EVENT = "task.response_created"
TASK_COMMENT_CREATED_EVENT = "task.comment_created"
TASK_ESTIMATE_EXCEEDS_DEADLINE_EVENT = "task.estimate_exceeds_deadline"

# projects-lpsi: edit/delete affordance window. Past this point, the comment
# is locked (preserves audit trail for anything older than the window). Slack-
# style soft cap — kept short to limit revisionism while still letting authors
# fix typos.
_COMMENT_EDIT_WINDOW = timedelta(minutes=5)


async def _notify_task_assigned(
    db: AsyncSession,
    task: Task,
    assignee_ids: list[UUID],
    sender: User,
) -> None:
    """Emit one task.assigned event per newly assigned user.

    The shared notifications consumer fans out to in-app row, dashboard
    kafka, and FCM push (same triple pattern as deadline_requests).
    """
    if not assignee_ids:
        return
    title = f"Yangi topshiriq: {task.title}"
    body = (task.description or "Sizga yangi topshiriq berildi.")[:240]
    data = {"task_id": str(task.id), "priority": task.priority.value}
    for uid in assignee_ids:
        await notifier.publish(
            db,
            NotificationEvent(
                user_id=uid,
                notif_type=_NOTIF_TASK_ASSIGNED,
                event_type=TASK_ASSIGNED_EVENT,
                title=title,
                body=body,
                data=data,
                sender_id=sender.id,
            ),
        )
async def _attach_assignment_delivery(
    db: AsyncSession, task: Task, out: TaskOut
) -> TaskOut:
    """Decorate AssigneeOut entries with latest task.assigned send-log row.

    Resolution: per assignee, find the newest send-log row with
    event_type='task.assigned' and triggered_at >= TaskAssignee.assigned_at.
    Returns 'pending' shape when no row exists yet (Celery hasn't run).
    """
    if not task.assignees:
        return out
    user_ids = [a.user_id for a in task.assignees]
    assigned_at = {a.user_id: a.assigned_at for a in task.assignees}
    latest = await latest_send_log_per_user(
        db,
        event_type=TASK_ASSIGNED_EVENT,
        user_ids=user_ids,
        since=assigned_at,
    )

    updated = []
    for a in out.assignees:
        log = latest.get(a.user_id)
        if log is None:
            updated.append(a.model_copy(update={"notification_outcome": "pending"}))
        else:
            updated.append(
                a.model_copy(
                    update={
                        "notification_outcome": log.outcome,
                        "notification_at": log.triggered_at,
                        "notification_skip_reason": log.skip_reason,
                    }
                )
            )
    return out.model_copy(update={"assignees": updated})

async def _attach_flow_state(db: AsyncSession, task: Task, out: TaskOut) -> TaskOut:
    """Surface TASK_FLOW.md §2.2 active flags + §11 deps + §9 next approver.

    Read-only decoration so the UI can render flag chips, LOCKED gate hints
    and the approve/reject CTA without extra round-trips.
    """
    flags = overdue_svc.with_derived_flag(
        await flag_svc.get_active_flags(db, task.id), task
    )

    deps = await db.execute(
        select(TaskDependency.depends_on_id).where(TaskDependency.task_id == task.id)
    )
    dep_ids = [r[0] for r in deps.all()]

    pending = None
    if task.status == TaskStatus.IN_REVIEW:
        pending = await approval_svc.get_next_pending(db, task.id)

    # projects-l350: latest REJECTED row (any round) so the rejection reason
    # stays visible after the task flips back to IN_PROGRESS. Falls back to
    # set_at when decided_at is missing — REJECTED rows always carry it, but
    # nulls-last is defence in depth.
    last_rej = (
        await db.execute(
            select(TaskApproval)
            .where(
                TaskApproval.task_id == task.id,
                TaskApproval.decision == TaskApprovalDecision.REJECTED,
            )
            .order_by(TaskApproval.decided_at.desc().nullslast())
            .limit(1)
        )
    ).scalar_one_or_none()

    # projects-raq5: comment counters for detail view (parity with bulk).
    cmt_row = (
        await db.execute(
            select(
                func.count(TaskComment.id),
                func.max(TaskComment.created_at),
            ).where(TaskComment.task_id == task.id)
        )
    ).one()
    comment_count = cmt_row[0] or 0
    last_comment_at = cmt_row[1]

    return out.model_copy(
        update={
            "active_flags": flags,
            "depends_on_ids": dep_ids,
            "pending_approval": pending,
            "last_rejection": (
                LastRejectionOut.model_validate(last_rej) if last_rej else None
            ),
            "comment_count": comment_count,
            "last_comment_at": last_comment_at,
        }
    )


async def _attach_flow_state_bulk(
    db: AsyncSession, tasks: list[Task], outs: list[TaskOut]
) -> list[TaskOut]:
    """Bulk variant of _attach_flow_state for the list endpoint.

    One query each for active flags + dep parents + pending approvals,
    keyed by task_id so we don't N+1 the page.
    """
    if not tasks:
        return outs
    from app.domains.tasks.models import TaskFlag, TaskApproval as TaskApprovalRow

    task_ids = [t.id for t in tasks]

    flags_rows = await db.execute(
        select(TaskFlag.task_id, TaskFlag.flag_type).where(
            TaskFlag.task_id.in_(task_ids), TaskFlag.resolved_at.is_(None)
        )
    )
    flags_by: dict[UUID, list[TaskFlagType]] = {}
    for tid, ft in flags_rows.all():
        flags_by.setdefault(tid, []).append(ft)

    deps_rows = await db.execute(
        select(TaskDependency.task_id, TaskDependency.depends_on_id).where(
            TaskDependency.task_id.in_(task_ids)
        )
    )
    deps_by: dict[UUID, list[UUID]] = {}
    for tid, dep_id in deps_rows.all():
        deps_by.setdefault(tid, []).append(dep_id)

    # projects-l350: latest REJECTED row per task across all rounds, surfaced
    # on every list response so clients render the rejection banner without
    # an extra round-trip. Loaded for ALL tasks in the page (not just
    # IN_REVIEW) since a rejected task drops to IN_PROGRESS but the reason
    # must persist.
    rej_rows = await db.execute(
        select(TaskApprovalRow)
        .where(
            TaskApprovalRow.task_id.in_(task_ids),
            TaskApprovalRow.decision == TaskApprovalDecision.REJECTED,
        )
        .order_by(TaskApprovalRow.decided_at.desc().nullslast())
    )
    last_rej_by: dict[UUID, TaskApprovalRow] = {}
    for r in rej_rows.scalars().all():
        last_rej_by.setdefault(r.task_id, r)

    # projects-raq5: comment count + most recent comment timestamp per task,
    # surfaced so the list view can render a count badge + "new comment"
    # indicator (the latter compared client-side against a locally-stored
    # last-seen-at, since there's no TaskCommentRead table).
    cmt_rows = await db.execute(
        select(
            TaskComment.task_id,
            func.count(TaskComment.id),
            func.max(TaskComment.created_at),
        )
        .where(TaskComment.task_id.in_(task_ids))
        .group_by(TaskComment.task_id)
    )
    comment_stats: dict[UUID, tuple[int, datetime]] = {
        tid: (cnt, last) for tid, cnt, last in cmt_rows.all()
    }

    review_ids = [t.id for t in tasks if t.status == TaskStatus.IN_REVIEW]
    pending_by: dict[UUID, dict] = {}
    if review_ids:
        max_round_rows = await db.execute(
            select(TaskApprovalRow.task_id, func.max(TaskApprovalRow.round))
            .where(TaskApprovalRow.task_id.in_(review_ids))
            .group_by(TaskApprovalRow.task_id)
        )
        round_by = dict(max_round_rows.all())
        if round_by:
            ap_rows = await db.execute(
                select(TaskApprovalRow)
                .where(TaskApprovalRow.task_id.in_(review_ids))
                .order_by(TaskApprovalRow.level.asc())
            )
            seen: set[UUID] = set()
            for row in ap_rows.scalars().all():
                if row.task_id in seen:
                    continue
                if row.round != round_by.get(row.task_id):
                    continue
                if row.decision == TaskApprovalDecision.PENDING:
                    pending_by[row.task_id] = {
                        "level": row.level,
                        "round": row.round,
                        "approver_id": row.approver_id,
                    }
                    seen.add(row.task_id)
                elif row.decision in (
                    TaskApprovalDecision.REJECTED,
                    TaskApprovalDecision.STALE,
                ):
                    seen.add(row.task_id)

    decorated: list[TaskOut] = []
    for t, o in zip(tasks, outs):
        cnt, last = comment_stats.get(t.id, (0, None))
        decorated.append(
            o.model_copy(
                update={
                    "active_flags": overdue_svc.flags_for(flags_by, t),
                    "depends_on_ids": deps_by.get(t.id, []),
                    "pending_approval": pending_by.get(t.id),
                    "last_rejection": (
                        LastRejectionOut.model_validate(last_rej_by[t.id])
                        if t.id in last_rej_by else None
                    ),
                    "comment_count": cnt,
                    "last_comment_at": last,
                }
            )
        )
    return decorated


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _load_task_query():
    return select(Task).options(
        # Ijrochi + uning bo'limi: ekranda «Xizmatlar bo'limidagi QA boshlig'i»
        # deb chizish uchun. `selectinload` zanjiri N+1 so'rovni oldini oladi —
        # 50 topshiriqli sahifa baribir bir necha so'rov bilan yuklanadi.
        selectinload(Task.assignees)
        .selectinload(TaskAssignee.user)
        .selectinload(User.department),
        # Yaratuvchi + uning bo'limi: «kim berdi» har bir ekranda kerak.
        selectinload(Task.creator).selectinload(User.department),
        selectinload(Task.supervisors).selectinload(TaskSupervisor.user).selectinload(User.department),
        selectinload(Task.blockers),
        selectinload(Task.form_fields),
    )


def _mine_filter(current_user: User):
    """Tasks the caller is directly involved in — creator, assignee or supervisor.

    Extracted so `list_tasks` and `overdue_count` cannot drift apart: the
    sidebar badge must count exactly the tasks the page would show.
    """
    assigned_to_me = Task.id.in_(
        select(TaskAssignee.task_id).where(TaskAssignee.user_id == current_user.id)
    )
    supervised_by_me = Task.id.in_(
        select(TaskSupervisor.task_id).where(TaskSupervisor.user_id == current_user.id)
    )
    return or_(assigned_to_me, supervised_by_me, Task.creator_id == current_user.id)


# "Bajarilgan" on the Topshiriqlar page = completed or archived. Cancelled is
# NOT done, so it stays on the unfinished side — mirrors `isDoneTask` in
# frontend/src/app/(app)/tasks/page.tsx.
_DONE_STATUSES = (TaskStatus.COMPLETED, TaskStatus.ARCHIVED)


# ── Source-table buckets ────────────────────────────────────────────────
# One definition shared by the dashboard's per-source counters and the
# drill-down list behind each number, so a cell that reads "7" opens exactly
# seven rows. CANCELLED belongs to no bucket on purpose: it counts towards
# "jami" but is neither new, in-flight, nor done.
_BUCKET_STATUSES: dict[str, tuple[TaskStatus, ...]] = {
    "new": (TaskStatus.CREATED, TaskStatus.ASSIGNED),
    "in_progress": (
        TaskStatus.LOCKED,
        TaskStatus.IN_PROGRESS,
        TaskStatus.BLOCKED,
    ),
    "in_review": (TaskStatus.IN_REVIEW,),
    "completed": (TaskStatus.COMPLETED, TaskStatus.ARCHIVED),
}

SourceBucket = Literal["total", "new", "in_progress", "in_review", "completed", "overdue"]


def _overdue_filter():
    """Kechikkan = an ACTIVE delayed flag on a non-finished task.

    Deliberately the FLAG, not `deadline < now` — same rule as
    `overdue_count`, so the dashboard's numbers agree with the sidebar badge.
    """
    from app.domains.tasks.models import TaskFlag

    return and_(
        Task.id.in_(
            select(TaskFlag.task_id).where(
                TaskFlag.flag_type == TaskFlagType.DELAYED,
                TaskFlag.resolved_at.is_(None),
            )
        ),
        Task.status.notin_(_DONE_STATUSES),
    )


def _bucket_filter(bucket: str):
    if bucket == "overdue":
        return _overdue_filter()
    statuses = _BUCKET_STATUSES.get(bucket)
    return Task.status.in_(statuses) if statuses else None


def _visibility_filter(current_user: User, scope: str):
    """Shared by `list_tasks` and the source-stats rollup.

    Elevated roles see wider slices; everyone else sees only what they created
    or were assigned. Raises 403 rather than silently narrowing, so a leader
    never mistakes a truncated table for the real org-wide picture.
    """
    mine_filter = _mine_filter(current_user)
    if scope == "mine":
        return mine_filter
    if scope == "department":
        if current_user.role not in (
            Role.BOLIM_BOSHLIGHI, Role.RAHBAR, Role.SUPER_ADMIN,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="scope=department requires elevated role",
            )
        if current_user.department_id is not None:
            return or_(mine_filter, Task.department_id == current_user.department_id)
        return mine_filter
    if scope == "all":
        if current_user.role not in (Role.RAHBAR, Role.SUPER_ADMIN):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="scope=all requires elevated role",
            )
        return None
    return mine_filter


def _effective_scope(current_user: User) -> str:
    """Widest scope this caller is allowed — the source table wants the whole
    picture for leaders without forcing the client to guess the role."""
    if current_user.role in (Role.RAHBAR, Role.SUPER_ADMIN):
        return "all"
    if current_user.role == Role.BOLIM_BOSHLIGHI:
        return "department"
    return "mine"


async def _require_task_view_access(
    db: AsyncSession, current_user: User, task_id: UUID
) -> Task:
    """Load a task only when it belongs to the caller's normal visible scope."""
    scope_filter = _visibility_filter(current_user, _effective_scope(current_user))
    stmt = select(Task).where(Task.id == task_id)
    if scope_filter is not None:
        stmt = stmt.where(scope_filter)
    task = (await db.execute(stmt)).scalar_one_or_none()
    if task is None:
        # Do not reveal whether a task outside the caller's scope exists.
        raise HTTPException(status_code=404)
    return task


async def _dashboard_visibility_filter(db: AsyncSession, current_user: User):
    """Dashboarddagi topshiriqlar: o'zi va bo'ysunuvchilarining ishlari.

    Rahbar uchun faqat uning xodimi ijrochi bo'lgan emas, balki o'sha xodim
    yaratgan topshiriq ham ko'rinadi. Teng darajadagi hamkasblar bu ko'lamga
    kirmaydi; super-admin bundan mustasno.
    """
    visible_ids = await dashboard_files_service.visible_assignee_ids(db, current_user)
    if visible_ids is None:
        return None
    return or_(
        Task.creator_id.in_(visible_ids),
        Task.id.in_(select(TaskAssignee.task_id).where(TaskAssignee.user_id.in_(visible_ids))),
        Task.id.in_(select(TaskSupervisor.task_id).where(TaskSupervisor.user_id.in_(visible_ids))),
    )


_ACTIVE_WORKLOAD_STATUSES = (
    TaskStatus.ASSIGNED,
    TaskStatus.IN_PROGRESS,
    TaskStatus.IN_REVIEW,
)


async def _reject_locked_assignees(db: AsyncSession, user_ids: List[UUID]) -> None:
    """TASK_FLOW.md §10: refuse to assign work to a repeat-offender lock.

    Returns nothing on success; raises HTTP 409 listing the offending users
    so the UI can surface which assignee(s) failed without a second probe.
    """
    if not user_ids:
        return
    rows = await db.execute(
        select(User.id, User.full_name).where(
            User.id.in_(user_ids), User.assignment_locked.is_(True)
        )
    )
    locked = rows.all()
    if not locked:
        return
    names = ", ".join(name for _, name in locked)
    raise HTTPException(
        status_code=409,
        detail=f"Assignment blocked: {names} have been locked from receiving new tasks",
    )


async def _workload_warnings(
    db: AsyncSession,
    user_ids: List[UUID],
    *,
    exclude_task_id: UUID | None = None,
) -> List[WorkloadWarning]:
    if not user_ids:
        return []
    threshold = settings.WORKLOAD_WARNING_THRESHOLD
    conditions = [
        TaskAssignee.user_id.in_(user_ids),
        Task.status.in_(_ACTIVE_WORKLOAD_STATUSES),
    ]
    if exclude_task_id is not None:
        conditions.append(Task.id != exclude_task_id)
    rows = await db.execute(
        select(
            TaskAssignee.user_id,
            User.full_name,
            func.count(Task.id),
        )
        .join(Task, Task.id == TaskAssignee.task_id)
        .join(User, User.id == TaskAssignee.user_id)
        .where(and_(*conditions))
        .group_by(TaskAssignee.user_id, User.full_name)
    )
    return [
        WorkloadWarning(user_id=uid, full_name=name, active_count=count)
        for uid, name, count in rows.all()
        if count >= threshold
    ]


async def _collect_descendant_ids(
    db: AsyncSession, root_id: UUID
) -> list[UUID]:
    """BFS over parent_task_id from `root_id`. Returns descendants only."""
    out: list[UUID] = []
    frontier: list[UUID] = [root_id]
    while frontier:
        rows = await db.execute(
            select(Task.id).where(Task.parent_task_id.in_(frontier))
        )
        children = [tid for (tid,) in rows.all()]
        if not children:
            break
        out.extend(children)
        frontier = children
    return out


async def _cascade_complete_descendants(
    db: AsyncSession, root_id: UUID, *, actor_id: UUID
) -> None:
    """projects-rl1p: when a task COMPLETES, finalise descendants left in IN_REVIEW.

    Defensive — under the normal flow each level is already COMPLETED by the
    time the parent's creator approves, but this guards interleavings where
    an intermediate is still pending review when the root creator approves.
    """
    desc_ids = await _collect_descendant_ids(db, root_id)
    if not desc_ids:
        return
    rows = (
        await db.execute(
            select(Task).where(
                Task.id.in_(desc_ids),
                Task.status == TaskStatus.IN_REVIEW,
            )
        )
    ).scalars().all()
    now = datetime.now(timezone.utc)
    for descendant in rows:
        old_status = descendant.status
        descendant.status = TaskStatus.COMPLETED
        descendant.completed_at = now
        db.add(AuditLog(
            entity_type="task", entity_id=str(descendant.id),
            action="status_changed",
            old_data={"status": old_status.value},
            new_data={
                "status": TaskStatus.COMPLETED.value,
                "via": "ancestor_cascade",
                "ancestor_id": str(root_id),
            },
            user_id=actor_id,
        ))
    await db.flush()


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    body: TaskCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # projects-rl1p: TASK_CREATE gates root-task creation. Sub-tasks are
    # created via the parent-assignee delegation rule below, so a XODIM
    # without TASK_CREATE can still spawn sub-tasks under a task they are
    # already executing.
    if body.parent_task_id is None:
        from app.domains.permissions import service as perm_service
        import redis.asyncio as aioredis
        _redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        if not await perm_service.has_permission(current_user, Permission.TASK_CREATE, db=db, redis=_redis):
            raise HTTPException(status_code=403, detail="Permission denied")

    # projects-rl1p: sub-task hierarchy. Creator must be an assignee on the
    # parent task; sub-task deadline must fall within the parent window.
    parent_task: Task | None = None
    if body.parent_task_id is not None:
        parent_task = (
            await db.execute(
                select(Task).where(Task.id == body.parent_task_id)
            )
        ).scalar_one_or_none()
        if parent_task is None:
            raise HTTPException(status_code=404, detail="Parent task not found")
        parent_assignee_ids = {
            a.user_id for a in (
                await db.execute(
                    select(TaskAssignee).where(TaskAssignee.task_id == parent_task.id)
                )
            ).scalars().all()
        }
        if (
            current_user.id != parent_task.creator_id
            and current_user.id not in parent_assignee_ids
        ):
            raise HTTPException(
                status_code=403,
                detail="Only assignees of the parent task can create sub-tasks under it",
            )
        if body.deadline is not None and parent_task.deadline is not None:
            # TZ: both sides normalised to aware-UTC before compare. A naive
            # datetime (client sent local wall-clock without offset) is treated
            # as UTC; comparing naive vs aware would otherwise raise TypeError.
            sub_dl = body.deadline if body.deadline.tzinfo else body.deadline.replace(tzinfo=timezone.utc)
            par_dl = parent_task.deadline if parent_task.deadline.tzinfo else parent_task.deadline.replace(tzinfo=timezone.utc)
            if sub_dl > par_dl:
                raise HTTPException(
                    status_code=400,
                    detail="Sub-task deadline must be within parent task deadline",
                )

    # projects-o9i1: admin task-flow gate. The assigner (creator) may only put
    # users allowed by the active TaskFlowRule policy on the assignee list —
    # department-head scoping, level band, creator exclusion. This is the
    # authoritative security boundary; the UI dropdown is a convenience mirror.
    from app.domains.taskflow import service as flow_service
    try:
        await flow_service.validate_assignment(db, current_user, body.assignee_ids)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    # TASK_FLOW.md §10: assignment is hard-blocked for locked offenders.
    # Done before the soft workload warning so a 409 short-circuits any
    # downstream side effects.
    await _reject_locked_assignees(db, body.assignee_ids)

    # TZ §5: soft workload warning — flag assignees already at/above active task threshold
    warnings = await _workload_warnings(db, body.assignee_ids)

    # samaradorlik-5ti.3: the recurrence schedule is resolved BEFORE the
    # deadline, because a recurring task's default deadline comes from the
    # recurrence clock time, not from the business calendar.
    rec_cron_expr: str | None = None
    rec_next_run: datetime | None = None
    rec_model = None  # structured recurrence, unsaved — used for the deadline
    if body.recurrence is not None:
        from app.domains.recurrences.models import TaskRecurrence
        from app.domains.recurrences.service import (
            build_cron_expr,
            compute_next,
            next_generation_at,
        )
        rec_body = body.recurrence
        try:
            if rec_body.recurrence_type is not None:
                rec_cron_expr = build_cron_expr(
                    rec_body.recurrence_type,
                    rec_body.time_of_day,
                    rec_body.day_of_week,
                    rec_body.day_of_month,
                    rec_body.quarter_start_month,
                )
                rec_model = TaskRecurrence(
                    timezone=rec_body.timezone,
                    recurrence_type=rec_body.recurrence_type,
                    time_of_day=rec_body.time_of_day,
                    day_of_week=rec_body.day_of_week,
                    day_of_month=rec_body.day_of_month,
                    quarter_start_month=rec_body.quarter_start_month,
                )
                # The template task covers the first occurrence, so the next
                # generation is due when that occurrence's deadline passes.
                rec_next_run = next_generation_at(rec_model)
            else:
                rec_cron_expr = rec_body.cron_expr
                rec_next_run = compute_next(rec_cron_expr, rec_body.timezone)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid recurrence config: {exc}")

    # Compute deadline
    deadline = body.deadline
    if not deadline:
        if rec_model is not None:
            # Recurring task without an explicit deadline: due at the recurrence
            # clock time. Today when that time is still ahead (a 20:00 daily
            # recurrence created at 19:40 is due tonight), otherwise the next
            # occurrence day — the same instant materialize_one() gives every
            # later occurrence. The business calendar default
            # (DEFAULT_DEADLINE_DAYS at end of business day) would otherwise
            # land on an unrelated date and time.
            from app.domains.recurrences.service import first_occurrence_deadline
            deadline = first_occurrence_deadline(rec_model)
        elif rec_next_run is not None:
            # Legacy raw-cron recurrence (no time_of_day): mirror the legacy
            # materialization rule — first fire + deadline_offset_hours.
            from datetime import timedelta
            deadline = rec_next_run + timedelta(
                hours=body.recurrence.deadline_offset_hours
            )
        elif body.type.value == "urgent":
            from datetime import timedelta
            deadline = datetime.now(timezone.utc) + timedelta(hours=settings.URGENT_TASK_DEADLINE_HOURS)
        else:
            from app.domains.calendar.service import business_deadline_default
            deadline = await business_deadline_default(
                db,
                datetime.now(timezone.utc),
                settings.DEFAULT_DEADLINE_DAYS,
                department_id=body.department_id,
            )
        if parent_task is not None and parent_task.deadline is not None:
            # Clamp computed default to the parent's window.
            if deadline > parent_task.deadline:
                deadline = parent_task.deadline

    if body.source_id is not None:
        from app.domains.task_sources import service as source_svc

        if await source_svc.get_source(db, body.source_id) is None:
            raise HTTPException(status_code=400, detail="Noma'lum topshiriq manbasi")

    task = Task(
        title=body.title,
        description=body.description,
        type=body.type,
        priority=body.priority,
        creator_id=current_user.id,
        department_id=body.department_id,
        source_id=body.source_id,
        deadline=deadline,
        tags=body.tags,
        repeat_config=body.repeat_config,
        status=TaskStatus.CREATED,
        parent_task_id=body.parent_task_id,
    )
    db.add(task)
    await db.flush()

    for uid in body.assignee_ids:
        is_responsible = (uid == body.responsible_assignee_id) or (len(body.assignee_ids) == 1)
        db.add(TaskAssignee(task_id=task.id, user_id=uid, is_responsible=is_responsible, status=TaskStatus.ASSIGNED))
    for uid in set(body.supervisor_ids):
        if uid != current_user.id:
            db.add(TaskSupervisor(task_id=task.id, user_id=uid))

    for dep_id in body.depends_on_ids:
        db.add(TaskDependency(task_id=task.id, depends_on_id=dep_id))

    # TASK_FLOW.md §11: child stays LOCKED until every parent is COMPLETED.
    task.status = await dependency_svc.initial_status_for_new_task(
        db, body.depends_on_ids
    )

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="created",
        new_data={"title": task.title, "assignees": [str(i) for i in body.assignee_ids], "supervisors": [str(i) for i in body.supervisor_ids]},
        user_id=current_user.id, user_email=current_user.email,
    ))

    # samaradorlik-5ti.3: atomic task + recurrence creation in one transaction.
    # cron_expr / next_run_at were resolved before the deadline computation
    # above (the deadline is derived from them), so they are reused verbatim.
    if body.recurrence is not None:
        from app.domains.recurrences.models import TaskRecurrence
        rec_body = body.recurrence

        rec_name = rec_body.name if rec_body.name else task.title
        db.add(TaskRecurrence(
            name=rec_name,
            description=rec_body.description,
            cron_expr=rec_cron_expr,
            timezone=rec_body.timezone,
            template_task_id=task.id,
            created_by=current_user.id,
            deadline_offset_hours=rec_body.deadline_offset_hours,
            active=rec_body.active,
            next_run_at=rec_next_run,
            recurrence_type=rec_body.recurrence_type,
            time_of_day=rec_body.time_of_day,
            day_of_week=rec_body.day_of_week,
            day_of_month=rec_body.day_of_month,
            quarter_start_month=rec_body.quarter_start_month,
        ))

    # samaradorlik-3vu.2: atomic task + form_fields creation in one transaction.
    if body.form_fields:
        for ff in body.form_fields:
            db.add(TaskFormField(
                task_id=task.id,
                field_type=ff.field_type,
                label=ff.label,
                order=ff.order,
                required=ff.required,
                sample_file_minio_key=ff.sample_file_minio_key,
                sample_file_name=ff.sample_file_name,
                instructions=ff.instructions,
            ))

    await db.commit()

    # Re-fetch with eager loads so TaskOut serialization has relationships without lazy IO
    result = await db.execute(_load_task_query().where(Task.id == task.id))
    task = result.scalar_one()

    await publish_task_created(
        task_id=str(task.id),
        creator_id=str(current_user.id),
        dept_id=str(body.department_id) if body.department_id else None,
        assignee_ids=[str(i) for i in body.assignee_ids],
    )

    await _notify_task_assigned(db, task, list(body.assignee_ids), current_user)
    await db.commit()

    out = TaskOut.model_validate(task)
    out = await _attach_flow_state(db, task, out)
    if warnings:
        out = out.model_copy(update={"workload_warnings": warnings})
    return out


@router.get("", response_model=dict)
async def list_tasks(
    status_filter: TaskStatus | None = Query(None, alias="status"),
    priority_filter: TaskPriority | None = Query(None, alias="priority"),
    type_filter: TaskType | None = Query(None, alias="type"),
    department_id: UUID | None = None,
    assignee_id: UUID | None = None,
    creator_id: UUID | None = None,
    search: str | None = None,
    deadline_from: datetime | None = Query(None),
    deadline_to: datetime | None = Query(None),
    needs_review: bool | None = Query(None),
    source_id: UUID | None = Query(None),
    unsourced: bool = Query(
        False,
        description="Only tasks with no source — the «Boshqa» dashboard row.",
    ),
    bucket: SourceBucket | None = Query(
        None,
        description="Dashboard source-table bucket — same definition as /tasks/source-stats.",
    ),
    delayed: Literal["all", "exclude", "pending", "done"] | None = Query(
        None,
        description="Filter by the active delayed flag for paginated task pages.",
    ),
    scope: Literal["mine", "department", "all", "auto", "dashboard"] = Query(
        "mine",
        description=(
            "`auto` = the caller's widest allowed scope — same rule as "
            "/tasks/source-stats, so a dashboard cell and its drill-down agree."
        ),
    ),
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # projects-r4x6: flat task list is strictly scoped to direct involvement —
    # creator OR assignee. Tasks delegated further down the chain (e.g. B's
    # sub-task to C, when caller is A who only created the root) are reachable
    # via the hierarchy/descendants endpoint, not this list. Elevated roles can
    # opt in to a wider view via `scope=department` / `scope=all`.
    q = _load_task_query()
    filters = []
    # Scope expression lives in `_mine_filter` so the overdue-count endpoint
    # below counts EXACTLY the tasks this list would show. Two copies of the
    # rule would drift, and a sidebar badge that disagrees with the page is
    # worse than no badge.

    # `auto` resolves to the caller's widest allowed scope — the same rule
    # /tasks/source-stats counts with, so a dashboard cell and the drill-down
    # behind it can never disagree.
    if scope == "dashboard":
        scope_filter = await _dashboard_visibility_filter(db, current_user)
    else:
        effective = _effective_scope(current_user) if scope == "auto" else scope
        scope_filter = _visibility_filter(current_user, effective)
    if scope_filter is not None:
        filters.append(scope_filter)

    if status_filter:
        filters.append(Task.status == status_filter)
    if priority_filter:
        filters.append(Task.priority == priority_filter)
    if type_filter:
        filters.append(Task.type == type_filter)
    if department_id:
        filters.append(Task.department_id == department_id)
    if assignee_id:
        filters.append(Task.id.in_(select(TaskAssignee.task_id).where(TaskAssignee.user_id == assignee_id)))
    if creator_id:
        filters.append(Task.creator_id == creator_id)
    if search:
        filters.append(or_(Task.title.ilike(f"%{search}%"), Task.description.ilike(f"%{search}%")))
    if deadline_from:
        filters.append(Task.deadline >= deadline_from)
    if deadline_to:
        filters.append(Task.deadline <= deadline_to)
    if needs_review is not None:
        # task-flow review queue: reviewers filter for flagged tasks.
        filters.append(Task.needs_review.is_(needs_review))
    if source_id:
        filters.append(Task.source_id == source_id)
    elif unsourced:
        filters.append(Task.source_id.is_(None))
    if bucket:
        bucket_filter = _bucket_filter(bucket)
        if bucket_filter is not None:
            filters.append(bucket_filter)
    if delayed:
        delayed_task_ids = select(TaskFlag.task_id).where(
            TaskFlag.flag_type == TaskFlagType.DELAYED,
            TaskFlag.resolved_at.is_(None),
        )
        if delayed == "exclude":
            filters.append(Task.id.not_in(delayed_task_ids))
        else:
            filters.append(Task.id.in_(delayed_task_ids))
            if delayed != "all":
                filters.append(
                    Task.status.in_(_DONE_STATUSES)
                    if delayed == "done"
                    else Task.status.notin_(_DONE_STATUSES)
                )

    count_result = await db.execute(select(func.count()).select_from(Task).where(*filters))
    total = count_result.scalar()

    result = await db.execute(
        q.where(*filters)
        .order_by(Task.created_at.desc(), Task.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    tasks = result.scalars().all()

    outs = [TaskOut.model_validate(t) for t in tasks]
    outs = await _attach_flow_state_bulk(db, list(tasks), outs)

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": outs,
    }


@router.get("/source-stats", response_model=dict)
async def source_stats(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Per-source task rollup for the dashboard's «Topshiriq manbalari» table.

    One row per admin-defined source, in the admin's drag-and-drop order, plus
    a trailing «Boshqa» row for tasks created before a source was picked —
    without it the column totals would not add up to the task count leaders
    see elsewhere, which reads as a bug.

    Visibility follows the caller's widest allowed scope (`_effective_scope`),
    and every counter reuses `_bucket_filter`, so clicking a number opens
    exactly the rows it counted.
    """
    from app.domains.task_sources.models import TaskSource

    scope_filter = await _dashboard_visibility_filter(db, current_user)
    base = [scope_filter] if scope_filter is not None else []

    def _bucket_sum(bucket: str):
        # COUNT over a CASE — rows outside the bucket yield NULL and are not
        # counted. (NULLIF(bool_expr, false) would leave Postgres unable to
        # infer the bound parameter's type.)
        return func.count(case((_bucket_filter(bucket), 1)))

    rows = await db.execute(
        select(
            Task.source_id,
            func.count(Task.id),
            _bucket_sum("completed"),
            _bucket_sum("in_review"),
            _bucket_sum("in_progress"),
            _bucket_sum("new"),
            _bucket_sum("overdue"),
        )
        .where(*base)
        .group_by(Task.source_id)
    )
    by_source = {
        source_id: {
            "total": int(total or 0),
            "completed": int(completed or 0),
            "in_review": int(in_review or 0),
            "in_progress": int(in_progress or 0),
            "new": int(new or 0),
            "overdue": int(overdue or 0),
        }
        for source_id, total, completed, in_review, in_progress, new, overdue in rows.all()
    }

    empty = {"total": 0, "completed": 0, "in_review": 0, "in_progress": 0, "new": 0, "overdue": 0}
    sources = (
        await db.execute(
            select(TaskSource).order_by(TaskSource.sort_order, TaskSource.name)
        )
    ).scalars().all()

    items = [
        {
            "source_id": str(s.id),
            "source_name": s.name,
            **by_source.get(s.id, empty),
        }
        for s in sources
    ]
    unsourced = by_source.get(None)
    if unsourced and unsourced["total"]:
        items.append({"source_id": None, "source_name": "Boshqa", **unsourced})

    return {"items": items}


@router.get("/overdue-count", response_model=dict)
async def overdue_count(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Kechikkan va hali bajarilmagan topshiriqlar soni — sidebar belgisi uchun.

    Definition, matching what the Topshiriqlar page calls
    `Kechikkan → Bajarilmagan`:

        an ACTIVE `delayed` flag  AND  status not in (completed, archived)

    Deliberately the FLAG, not `deadline < now`. The page's counters read the
    flag (`active_flags.includes("delayed")`), which Celery sets and never
    clears; a badge computed from raw deadlines would show a different number
    than the page right next to it.

    Scoped through `_mine_filter` — the same expression `list_tasks` uses for
    `scope=mine`, so two users never see each other's numbers.
    """
    from app.domains.tasks.models import TaskFlag, TaskFlagType

    delayed_active = Task.id.in_(
        select(TaskFlag.task_id).where(
            TaskFlag.flag_type == TaskFlagType.DELAYED,
            TaskFlag.resolved_at.is_(None),
        )
    )
    total = (
        await db.execute(
            select(func.count(Task.id)).where(
                _mine_filter(current_user),
                delayed_active,
                Task.status.notin_(_DONE_STATUSES),
            )
        )
    ).scalar_one()
    return {"count": int(total or 0)}


@router.get("/workload-check", response_model=WorkloadCheckOut)
async def workload_check(
    user_ids: List[UUID] = Query(..., alias="user_ids"),
    exclude_task_id: UUID | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return assignees already at/above active-task threshold (TZ §5)."""
    entries = await _workload_warnings(db, user_ids, exclude_task_id=exclude_task_id)
    return WorkloadCheckOut(threshold=settings.WORKLOAD_WARNING_THRESHOLD, entries=entries)


_VOICE_PRIORITY_MAP = {
    "yuqori": "high",
    "o'rta": "medium",
    "past": "low",
}


@router.post("/voice-draft", response_model=VoiceTaskDraftOut, status_code=status.HTTP_200_OK)
async def voice_draft(
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission(Permission.TASK_CREATE)),
):
    """Ovozdan bitta topshiriq qoralama maydonlarini ajratib beradi.

    Audio transkripsiya qilinadi va Gemini title/description/priority/deadline
    maydonlarini qaytaradi. Hech qanday Task yoki belgilash yaratilmaydi —
    foydalanuvchi natijani ko'rib chiqib, qo'lda tasdiqlaydi.
    """
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Audio bo'sh")

    # Brauzerdagi 5-daqiqalik chegara faqat UX — endpoint har qanday blobni
    # qabul qilaverardi. Juda uzun yozuv Gemini javob budjetini to'ldiradi.
    if len(data) > settings.VOICE_UPLOAD_MAX_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Ovoz yozuvi juda uzun — qisqaroq yozib qayta urinib ko'ring",
        )

    mime = file.content_type or "audio/webm"

    try:
        transcript = await vo_gemini.transcribe(data, mime)
    except Exception as exc:
        logger.exception("voice-draft: transcribe failed")
        raise HTTPException(status_code=502, detail="Ovozni tahlil qilishda xatolik") from exc

    if not transcript.strip():
        raise HTTPException(status_code=400, detail="Nutq aniqlanmadi")

    try:
        extracted = await vo_gemini.extract_single_task(transcript)
    except vo_gemini.GeminiOutputTooLong as exc:
        logger.warning("voice-draft: Gemini javobi MAX_TOKENS ga tiqildi")
        raise HTTPException(
            status_code=413,
            detail="Nutq juda uzun — qisqaroq yozib qayta urinib ko'ring",
        ) from exc
    except Exception as exc:
        logger.exception("voice-draft: extract_single_task failed")
        raise HTTPException(status_code=502, detail="Ovozni tahlil qilishda xatolik") from exc

    priority = _VOICE_PRIORITY_MAP.get(extracted.get("priority", ""), "medium")

    return VoiceTaskDraftOut(
        transcript=transcript,
        title=extracted.get("title", ""),
        description=extracted.get("description", ""),
        priority=priority,
        deadline=extracted.get("due_date") or None,
    )


@router.post("/quick-voice", response_model=dict, status_code=status.HTTP_202_ACCEPTED)
async def create_quick_voice_task(
    file: UploadFile | None = File(None),
    assignee_ids: List[UUID] = Form(...),
    text: str | None = Form(None),
    files: List[UploadFile] = File(default_factory=list),
    source_id: UUID | None = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_CREATE)),
):
    """Quick task with an optional voice note, text and/or attachments.

    Audio keeps the established asynchronous transcription/Telegram flow.  A
    text/file-only task is created and notified through the ordinary task
    assignment path immediately.
    """
    # Takroriy id bir xodimga ikki marta xabar yubormasin.
    assignee_ids = list(dict.fromkeys(assignee_ids))
    if not assignee_ids:
        raise HTTPException(status_code=422, detail="Kamida bitta ijrochi tanlang")

    from app.domains.taskflow import service as flow_service

    try:
        await flow_service.validate_assignment(db, current_user, assignee_ids)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await _reject_locked_assignees(db, assignee_ids)

    text_value = (text or "").strip() or None
    audio: bytes | None = None
    mime: str | None = None
    if file is not None:
        audio = await file.read()
        mime = file.content_type or "audio/webm"
        if not audio:
            audio = None
        elif not mime.startswith("audio/"):
            raise HTTPException(
                status_code=415, detail="Ovoz fayli formati noto'g'ri"
            )
        elif len(audio) > settings.VOICE_UPLOAD_MAX_BYTES:
            raise HTTPException(status_code=413, detail="Ovoz yozuvi hajmi juda katta")

    uploads: list[tuple[UploadFile, bytes]] = []
    quick_file_limit = (
        _QUICK_MAX_FILES_WITH_AUDIO if audio is not None else _QUICK_MAX_FILES
    )
    if len(files) > quick_file_limit:
        raise HTTPException(
            status_code=400,
            detail=f"Ko'pi bilan {quick_file_limit} ta fayl biriktirish mumkin",
        )
    for attachment in files:
        data = await attachment.read()
        if not data:
            continue
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Fayl hajmi ruxsat etilgan chegaradan oshdi",
            )
        uploads.append((attachment, data))

    if not (audio or text_value or uploads):
        raise HTTPException(
            status_code=400, detail="Yuborish uchun ovoz, matn yoki fayl kerak"
        )

    total_bytes = (len(audio) if audio else 0) + sum(len(data) for _, data in uploads)
    if total_bytes > _QUICK_MAX_TOTAL_BYTES:
        raise HTTPException(
            status_code=413,
            detail=(
                f"Yuborish hajmi {_QUICK_MAX_TOTAL_BYTES // (1024 * 1024)} MB "
                "dan oshmasligi kerak"
            ),
        )

    if source_id is not None:
        from app.domains.task_sources import service as source_svc

        if await source_svc.get_source(db, source_id) is None:
            raise HTTPException(status_code=400, detail="Noma'lum topshiriq manbasi")

    from app.domains.calendar.service import business_deadline_default

    deadline = await business_deadline_default(
        db,
        datetime.now(timezone.utc),
        settings.DEFAULT_DEADLINE_DAYS,
        department_id=current_user.department_id,
    )
    task = Task(
        title=(
            "Ovozli tezkor topshiriq"
            if audio
            else (text_value or "Fayl biriktirilgan tezkor topshiriq")[:500]
        ),
        description=(
            "Ovozli topshiriq tahlil qilinmoqda…"
            + (f"\n\n{_QUICK_TYPED_NOTE_PREFIX}{text_value}" if text_value else "")
            if audio
            else text_value
        ),
        type=TaskType.TEAM if len(assignee_ids) > 1 else TaskType.SIMPLE,
        priority=TaskPriority.MEDIUM,
        creator_id=current_user.id,
        department_id=current_user.department_id,
        source_id=source_id,
        deadline=deadline,
        status=TaskStatus.ASSIGNED,
        tags=(["voice", "quick"] if audio else ["quick"]),
    )
    db.add(task)
    await db.flush()

    for index, uid in enumerate(assignee_ids):
        db.add(
            TaskAssignee(
                task_id=task.id,
                user_id=uid,
                is_responsible=index == 0,
                status=TaskStatus.ASSIGNED,
            )
        )

    file_id: uuid.UUID | None = None
    uploaded_keys: list[str] = []
    try:
        if audio:
            file_id = uuid.uuid4()
            extension = "ogg" if "ogg" in (mime or "") else "webm"
            filename = f"ovozli-topshiriq.{extension}"
            key = f"tasks/{task.id}/{file_id}/{filename}"
            put_object(key, audio, mime or "audio/webm")
            uploaded_keys.append(key)
            db.add(
                TaskFile(
                    id=file_id, task_id=task.id, user_id=current_user.id,
                    minio_key=key, filename=filename, size_bytes=len(audio), content_type=mime,
                )
            )
        for attachment, data in uploads:
            attachment_id = uuid.uuid4()
            filename = (attachment.filename or "fayl").replace("/", "_").replace("\\", "_")[:255]
            key = f"tasks/{task.id}/{attachment_id}/{filename}"
            put_object(key, data, attachment.content_type or "application/octet-stream")
            uploaded_keys.append(key)
            db.add(
                TaskFile(
                    id=attachment_id, task_id=task.id, user_id=current_user.id,
                    minio_key=key, filename=filename, size_bytes=len(data),
                    content_type=attachment.content_type or "application/octet-stream",
                )
            )
        db.add(
            AuditLog(
                entity_type="task",
                entity_id=str(task.id),
                action="quick_voice_created",
                new_data={
                    "assignees": [str(i) for i in assignee_ids],
                    "audio_file_id": str(file_id) if file_id else None,
                    "files": len(uploads),
                    "source_id": str(source_id) if source_id else None,
                },
                user_id=current_user.id,
                user_email=current_user.email,
            )
        )
        await db.commit()
    except Exception:
        # MinIO writes are outside the DB transaction. Compensate every object
        # already written when any later upload or the final commit fails.
        await db.rollback()
        for uploaded_key in uploaded_keys:
            try:
                delete_object(uploaded_key)
            except Exception:  # noqa: BLE001 — preserve the original failure
                logger.exception(
                    "quick-voice: orphan upload cleanup failed key=%s", uploaded_key
                )
        raise

    # Brokerga topshirish millisekundlik; STT/AI/Telegram request ichida emas.
    # Voice worker itself sends Telegram audio, so do not also publish the
    # normal assignment notification for that branch.
    if not audio:
        await publish_task_created(
            task_id=str(task.id), creator_id=str(current_user.id),
            dept_id=str(task.department_id) if task.department_id else None,
            assignee_ids=[str(i) for i in assignee_ids],
        )
        await _notify_task_assigned(db, task, assignee_ids, current_user)
        await db.commit()
        return {"id": str(task.id), "status": "created", "analysis_status": "not_required"}

    from app.celery.tasks.quick_voice_task import process_quick_voice_task

    job_args = (
        str(task.id),
        str(file_id),
        str(current_user.id),
        [str(i) for i in assignee_ids],
    )
    analysis_status = "queued"
    try:
        process_quick_voice_task.delay(*job_args)
    except Exception:
        # Broker publish can be ambiguous: a worker may already be running even
        # though `.delay()` raised. Compete for one row-locked delivery claim so
        # exactly one side sends the assignment message.
        logger.exception("quick-voice: celery enqueue failed")
        analysis_status = "queue_failed"
        try:
            claimed_task = (
                await db.execute(
                    select(Task)
                    .where(Task.id == task.id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).scalar_one()
            delivery_markers = set(claimed_task.tags or [])
            worker_has_claim = any(
                marker == "quick_voice_delivery_worker"
                or marker.startswith("quick_voice_delivery_worker:")
                for marker in delivery_markers
            )
            if worker_has_claim:
                # The allegedly failed publish did reach a worker; it owns
                # Telegram/event delivery and will also perform STT.
                analysis_status = "queued"
                await db.rollback()
            else:
                claimed_task.description = (
                    "Audio saqlandi, lekin background tahlil navbatiga yuborilmadi."
                    + (f"\n\n{_QUICK_TYPED_NOTE_PREFIX}{text_value}" if text_value else "")
                )
                # While fallback fan-out is active, an ambiguously enqueued
                # worker retries instead of racing the Telegram consumer. Each
                # recipient is marked only after its own notifier call returns.
                delivery_markers.add(_QUICK_FALLBACK_IN_PROGRESS)
                claimed_task.tags = list(delivery_markers)
                await db.commit()

                try:
                    await publish_task_created(
                        task_id=str(claimed_task.id),
                        creator_id=str(current_user.id),
                        dept_id=(
                            str(claimed_task.department_id)
                            if claimed_task.department_id
                            else None
                        ),
                        assignee_ids=[str(i) for i in assignee_ids],
                    )
                except Exception:  # noqa: BLE001 — Telegram must still be attempted
                    logger.exception("quick-voice: fallback task event publish failed")
                else:
                    delivery_markers.add("quick_voice_event_published")
                    claimed_task.tags = list(delivery_markers)
                    await db.commit()

                for uid in assignee_ids:
                    try:
                        await _notify_task_assigned(
                            db, claimed_task, [uid], current_user
                        )
                    except Exception:  # noqa: BLE001 — repair missing uid in worker
                        await db.rollback()
                        logger.exception(
                            "quick-voice: fallback notification failed user=%s", uid
                        )
                        claimed_task = (
                            await db.execute(
                                select(Task)
                                .where(Task.id == task.id)
                                .with_for_update()
                                .execution_options(populate_existing=True)
                            )
                        ).scalar_one()
                        delivery_markers = set(claimed_task.tags or [])
                        continue
                    delivery_markers.add(f"quick_voice_audio:{uid}")
                    delivery_markers.add(f"quick_voice_files:{uid}")
                    delivery_markers.add(f"quick_voice_notification:{uid}")
                    claimed_task.tags = list(delivery_markers)
                    await db.commit()

                claimed_task = (
                    await db.execute(
                        select(Task)
                        .where(Task.id == task.id)
                        .with_for_update()
                        .execution_options(populate_existing=True)
                    )
                ).scalar_one()
                delivery_markers = set(claimed_task.tags or [])
                delivery_markers.discard(_QUICK_FALLBACK_IN_PROGRESS)
                delivery_markers.add(_QUICK_FALLBACK_COMPLETE)
                delivery_markers.add("quick_voice_delivery_fallback")
                claimed_task.tags = list(delivery_markers)
                await db.commit()
        except Exception:  # noqa: BLE001 — task durability wins over fallback delivery
            await db.rollback()
            logger.exception("quick-voice: fallback assignment notification failed")
            # Keep an honest durable state when neither broker nor the fallback
            # could deliver. Do not claim delivery; a later worker retry may
            # still acquire the worker claim and send the audio.
            failed_task = (
                await db.execute(
                    select(Task)
                    .where(Task.id == task.id)
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
            ).scalar_one()
            failed_markers = set(failed_task.tags or [])
            worker_has_claim = any(
                marker == "quick_voice_delivery_worker"
                or marker.startswith("quick_voice_delivery_worker:")
                for marker in failed_markers
            )
            if worker_has_claim:
                analysis_status = "queued"
                await db.rollback()
            elif _QUICK_FALLBACK_IN_PROGRESS in failed_markers:
                # Release an interrupted fan-out so a confirmed worker retry
                # can repair every recipient without a completion marker.
                failed_markers.discard(_QUICK_FALLBACK_IN_PROGRESS)
                failed_markers.add(_QUICK_FALLBACK_COMPLETE)
                failed_markers.add("quick_voice_delivery_fallback")
                failed_task.tags = list(failed_markers)
                await db.commit()
            else:
                failed_task.description = (
                    "Audio saqlandi, lekin background tahlil va xabar navbatiga "
                    "yuborilmadi."
                    + (f"\n\n{_QUICK_TYPED_NOTE_PREFIX}{text_value}" if text_value else "")
                )
                await db.commit()
    return {
        "id": str(task.id),
        "status": "created",
        "analysis_status": analysis_status,
    }


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await _require_task_view_access(db, current_user, task_id)
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)
    out = TaskOut.model_validate(task)
    out = await _attach_assignment_delivery(db, task, out)
    return await _attach_flow_state(db, task, out)


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: UUID,
    body: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_UPDATE)),
):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)
    is_supervisor = any(row.user_id == current_user.id for row in task.supervisors)

    updates = body.model_dump(exclude_none=True)

    # TZ §5 + TASK_FLOW §7: deadline change while DELAYED flag active requires
    # an overdue_reason. (Overdue is a sub-state flag now, not a status.)
    if "deadline" in updates and not updates.get("overdue_reason"):
        if await flag_svc.has_flag(db, task.id, TaskFlagType.DELAYED):
            raise HTTPException(
                status_code=400,
                detail="overdue_reason required when changing deadline on a delayed task",
            )

    old_data = {"title": task.title, "priority": task.priority.value, "deadline": str(task.deadline)}
    for field, value in updates.items():
        setattr(task, field, value)

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="updated", old_data=old_data,
        new_data=body.model_dump(exclude_none=True),
        user_id=current_user.id, user_email=current_user.email,
    ))
    await db.commit()

    # Re-read through the eager-loading query before serializing. `db.refresh()`
    # only reloads column attributes, so TaskOut's `assignees` / `form_fields`
    # would be lazy-loaded during validation — which raises MissingGreenlet on
    # the async engine and turned every PATCH into a 500. Same pattern as every
    # other write endpoint here.
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one()
    return await _attach_flow_state(db, task, TaskOut.model_validate(task))


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Topshiriqni faqat yaratuvchi yoki super-admin o'chira oladi."""
    task = await db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404)
    if task.creator_id != current_user.id and current_user.role != Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Only the task creator can delete this task")

    # Bog'lanishning ikki tomoni ham bo'lishi mumkin: boshqa task bu taskga
    # tayangan yoki bu task boshqa taskning takroriy nusxasi bo'lgan. FK
    # cheklovlari o'chirishni to'xtatmasligi uchun ular oldindan uziladi.
    await db.execute(
        delete(TaskDependency).where(
            or_(TaskDependency.task_id == task.id, TaskDependency.depends_on_id == task.id)
        )
    )
    await db.execute(
        update(Task)
        .where(Task.parent_recurring_id == task.id)
        .values(parent_recurring_id=None)
    )
    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id), action="deleted",
        old_data={"title": task.title, "status": task.status.value},
        new_data=None, user_id=current_user.id, user_email=current_user.email,
    ))
    await db.delete(task)
    await db.commit()


@router.patch("/{task_id}/assignees", response_model=TaskOut)
async def update_assignees(
    task_id: UUID,
    body: AssigneesUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_UPDATE)),
):
    """Replace assignee list for a task. TZ §5: soft workload warning on 200."""
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)

    existing = {a.user_id: a for a in task.assignees}
    new_ids = set(body.assignee_ids)
    responsible = body.responsible_assignee_id
    if responsible is None and len(body.assignee_ids) == 1:
        responsible = body.assignee_ids[0]
    if responsible is not None and responsible not in new_ids:
        raise HTTPException(status_code=400, detail="responsible_assignee_id must be in assignee_ids")

    # Warn based on post-change roster (excluding this task so re-adds aren't double-counted)
    warnings = await _workload_warnings(db, list(new_ids), exclude_task_id=task.id)

    old_ids = set(existing.keys())
    removed = old_ids - new_ids
    added = new_ids - old_ids

    # admin task-flow gate (same boundary as create): the reassigner may only
    # ADD users allowed by their active TaskFlowRule. Applied to added-only so a
    # pre-existing assignee that later fell outside policy isn't force-removed.
    # Hard-reject here (not the review-flag flow) — this is a direct, interactive
    # edit by a logged-in user, mirroring POST /tasks.
    from app.domains.taskflow import service as flow_service
    try:
        await flow_service.validate_assignment(db, current_user, list(added))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    # Lock check applies only to *added* users — leaving an existing
    # assignee in place after they were locked elsewhere is fine.
    await _reject_locked_assignees(db, list(added))

    for uid in removed:
        await db.delete(existing[uid])
    for uid in added:
        db.add(TaskAssignee(
            task_id=task.id,
            user_id=uid,
            is_responsible=(uid == responsible),
            status=TaskStatus.ASSIGNED,
        ))
    for uid, row in existing.items():
        if uid in new_ids:
            row.is_responsible = (uid == responsible)

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="assignees_updated",
        old_data={"assignee_ids": [str(i) for i in old_ids]},
        new_data={
            "assignee_ids": [str(i) for i in new_ids],
            "responsible_assignee_id": str(responsible) if responsible else None,
        },
        user_id=current_user.id, user_email=current_user.email,
    ))
    await db.commit()

    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one()

    # Notify only newly added assignees so re-saves don't spam existing ones.
    if added:
        await _notify_task_assigned(db, task, list(added), current_user)
        await db.commit()

    out = TaskOut.model_validate(task)
    if warnings:
        out = out.model_copy(update={"workload_warnings": warnings})
    return await _attach_assignment_delivery(db, task, out)


@router.patch("/{task_id}/supervisors", response_model=TaskOut)
async def update_supervisors(
    task_id: UUID,
    body: SupervisorsUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_UPDATE)),
):
    """Nazoratchilarni almashtiradi; bo'sh ro'yxat eski default holatdir."""
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404)
    if task.creator_id != current_user.id and current_user.role != Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Only the task creator can change supervisors")
    existing = {row.user_id: row for row in task.supervisors}
    new_ids = set(body.supervisor_ids) - {task.creator_id}
    for uid in set(existing) - new_ids:
        await db.delete(existing[uid])
    for uid in new_ids - set(existing):
        db.add(TaskSupervisor(task_id=task.id, user_id=uid))
    await db.commit()
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one()
    return await _attach_flow_state(db, task, TaskOut.model_validate(task))


CANCEL_ALLOWED_ROLES = (Role.RAHBAR, Role.BOLIM_BOSHLIGHI, Role.SUPER_ADMIN)
TASK_CANCELLED_EVENT = "task.cancelled"


async def _notify_task_cancelled(
    db: AsyncSession,
    task: Task,
    recipient_ids: list[UUID],
    reason: str,
    sender: User,
) -> None:
    if not recipient_ids:
        return
    title = f"Topshiriq bekor qilindi: {task.title}"
    body = (reason or "")[:240]
    data = {"task_id": str(task.id), "reason": reason[:240]}
    for uid in recipient_ids:
        await notifier.publish(
            db,
            NotificationEvent(
                user_id=uid,
                notif_type=_NOTIF_TASK_CANCELLED,
                event_type=TASK_CANCELLED_EVENT,
                title=title,
                body=body,
                data=data,
                sender_id=sender.id,
            ),
        )


@router.post("/{task_id}/cancel", response_model=TaskOut)
async def cancel_task(
    task_id: UUID,
    body: TaskCancelRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Cancel a task — TASK_FLOW.md §4 + §12.

    Allowed only for Rahbar / Bo'lim boshlig'i / Super Admin. Terminal: only
    ARCHIVED can follow. Notifies creator + all assignees, emits
    `task.cancelled` Kafka event, writes audit log.
    """
    if current_user.role not in CANCEL_ALLOWED_ROLES:
        raise HTTPException(status_code=403, detail="Only Rahbar / Bo'lim boshlig'i can cancel tasks")

    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)

    if task.status in (TaskStatus.CANCELLED, TaskStatus.ARCHIVED, TaskStatus.COMPLETED):
        raise HTTPException(
            status_code=400,
            detail=f"Cannot cancel task in {task.status.value} state",
        )

    old_status = task.status
    now = datetime.now(timezone.utc)
    task.status = TaskStatus.CANCELLED
    task.cancelled_at = now
    task.cancelled_by = current_user.id
    task.cancellation_reason = body.reason

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="cancelled",
        old_data={"status": old_status.value},
        new_data={"status": TaskStatus.CANCELLED.value, "reason": body.reason},
        user_id=current_user.id, user_email=current_user.email,
    ))

    assignee_ids = [a.user_id for a in task.assignees]
    recipient_ids = list({*assignee_ids, task.creator_id} - {current_user.id})
    await _notify_task_cancelled(db, task, recipient_ids, body.reason, current_user)

    # TASK_FLOW.md §11: cancellation propagates to all descendants.
    await dependency_svc.cascade_cancel_descendants(
        db, task.id, actor_id=current_user.id, parent_reason=body.reason
    )

    await db.commit()

    await publish_task_cancelled(
        task_id=str(task.id),
        cancelled_by=str(current_user.id),
        reason=body.reason,
        dept_id=str(task.department_id) if task.department_id else None,
        creator_id=str(task.creator_id),
        assignee_ids=[str(uid) for uid in assignee_ids],
    )

    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one()
    return await _attach_flow_state(db, task, TaskOut.model_validate(task))


@router.get(
    "/{task_id}/cascade-preview",
    response_model=List[TaskCascadePreviewItem],
)
async def cancel_cascade_preview(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Non-terminal descendants that would auto-cancel — TASK_FLOW.md §11.

    Same auth as POST /cancel: only roles allowed to cancel can preview the
    cascade. Used by the frontend confirmation modal so the canceller sees
    which child tasks will be auto-cancelled before they submit.
    """
    if current_user.role not in CANCEL_ALLOWED_ROLES:
        raise HTTPException(status_code=403, detail="Only Rahbar / Bo'lim boshlig'i can cancel tasks")

    exists = await db.execute(select(Task.id).where(Task.id == task_id))
    if exists.scalar_one_or_none() is None:
        raise HTTPException(status_code=404)

    affected = await dependency_svc.preview_cascade_cancel(db, task_id)
    return [TaskCascadePreviewItem.model_validate(t) for t in affected]


TASK_APPROVAL_DECIDED_EVENT = "task.approval_level_decided"
TASK_APPROVAL_REJECTED_EVENT = "task.approval_rejected"


async def _notify_approval_event(
    db: AsyncSession,
    task: Task,
    recipient_ids: list[UUID],
    title: str,
    body_text: str,
    payload: dict,
    sender: User,
    *,
    notif_type: str = _NOTIF_APPROVAL_LEVEL_DECIDED,
    event_type: str = TASK_APPROVAL_DECIDED_EVENT,
) -> None:
    if not recipient_ids:
        return
    for uid in recipient_ids:
        await notifier.publish(
            db,
            NotificationEvent(
                user_id=uid,
                notif_type=notif_type,
                event_type=event_type,
                title=title,
                body=body_text,
                data=payload,
                sender_id=sender.id,
            ),
        )


@router.get("/{task_id}/approvals", response_model=List[TaskApprovalOut])
async def list_task_approvals(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not await _task_exists(db, task_id):
        raise HTTPException(status_code=404)
    rows = await db.execute(
        select(TaskApproval, User.full_name)
        .join(User, User.id == TaskApproval.approver_id, isouter=True)
        .where(TaskApproval.task_id == task_id)
        .order_by(TaskApproval.round.asc(), TaskApproval.level.asc())
    )
    return [
        TaskApprovalOut(
            id=r.id,
            approver_id=r.approver_id,
            approver_name=full_name,
            level=r.level,
            round=r.round,
            decision=r.decision,
            decided_at=r.decided_at,
            reason=r.reason,
        )
        for r, full_name in rows.all()
    ]


@router.post("/{task_id}/approve", response_model=TaskApprovalOut)
async def approve_task(
    task_id: UUID,
    body: TaskApprovalAction,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record an APPROVED decision at the caller's pending approval row.

    Caller must be the next pending approver in the active round (no level
    skipping). When the highest level approves, the chain is complete; the
    actual IN_REVIEW → COMPLETED transition is gated separately (ck0).
    """
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)
    if task.status != TaskStatus.IN_REVIEW:
        raise HTTPException(status_code=400, detail="Task is not in IN_REVIEW")

    try:
        row = await approval_svc.record_decision(
            db,
            task_id=task.id,
            approver_id=current_user.id,
            decision=TaskApprovalDecision.APPROVED,
            reason=body.reason,
        )
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except (ValueError, LookupError) as e:
        raise HTTPException(status_code=400, detail=str(e))

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="approval_decided",
        new_data={
            "decision": "approved",
            "level": row.level,
            "round": row.round,
            "reason": body.reason,
        },
        user_id=current_user.id, user_email=current_user.email,
    ))

    chain_done = await approval_svc.is_chain_fully_approved(db, task.id)
    next_uid = await approval_svc.get_next_approver(db, task.id)

    # projects-rl1p: chain is creator-only (single L0 row). When that row is
    # APPROVED the task transitions IN_REVIEW → COMPLETED in the same call so
    # the spec's "one click = done" UX holds. Cascade-complete still runs
    # because root-task completion finalises any descendants left in review.
    auto_completed = False
    if chain_done and task.status == TaskStatus.IN_REVIEW:
        old_status = task.status
        task.status = TaskStatus.COMPLETED
        task.completed_at = datetime.now(timezone.utc)
        await dependency_svc.unlock_dependents(db, task.id, actor_id=current_user.id)
        await task_flow.resolve_dependency_blockers_for(
            db, task.id, resolver_id=current_user.id
        )
        await _cascade_complete_descendants(db, task.id, actor_id=current_user.id)
        db.add(AuditLog(
            entity_type="task", entity_id=str(task.id),
            action="status_changed",
            old_data={"status": old_status.value},
            new_data={
                "status": TaskStatus.COMPLETED.value,
                "via": "approval_auto_complete",
            },
            user_id=current_user.id, user_email=current_user.email,
        ))
        auto_completed = True

    notify_payload = {
        "task_id": str(task.id),
        "decision": "approved",
        "level": row.level,
        "round": row.round,
        "chain_complete": chain_done,
        "auto_completed": auto_completed,
    }
    recipients: set[UUID] = {task.creator_id}
    if next_uid:
        recipients.add(next_uid)
    # projects-rl1p: notify executors + the parent-task creator on completion
    # so that the next person in the delegation chain knows their task can
    # advance.
    if auto_completed:
        for a in task.assignees:
            recipients.add(a.user_id)
        if task.parent_task_id is not None:
            parent = await db.get(Task, task.parent_task_id)
            if parent is not None:
                recipients.add(parent.creator_id)
    recipients.discard(current_user.id)
    title = (
        f"Topshiriq tasdiqlandi (yakunlandi): {task.title}"
        if chain_done
        else f"Topshiriq tasdiqlandi: {task.title}"
    )
    body_text = (body.reason or "")[:240]
    await _notify_approval_event(
        db, task, list(recipients), title, body_text, notify_payload, current_user
    )

    if auto_completed:
        await publish_task_status_changed(
            task_id=str(task.id),
            old_status=TaskStatus.IN_REVIEW.value,
            new_status=TaskStatus.COMPLETED.value,
            changed_by=str(current_user.id),
            dept_id=str(task.department_id) if task.department_id else None,
        )

    await db.commit()
    await db.refresh(row)
    return TaskApprovalOut.model_validate(row)


@router.post("/{task_id}/reject", response_model=TaskApprovalOut)
async def reject_task(
    task_id: UUID,
    body: TaskApprovalAction,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record a REJECTED decision; reverts task to IN_PROGRESS.

    Reason is required. All remaining PENDING rows in the active round are
    marked STALE so a new round must start (next IN_REVIEW transition).
    """
    if not body.reason or len(body.reason.strip()) < 3:
        raise HTTPException(status_code=400, detail="reason required (min 3 chars)")

    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)
    if task.status != TaskStatus.IN_REVIEW:
        raise HTTPException(status_code=400, detail="Task is not in IN_REVIEW")

    try:
        row = await approval_svc.record_decision(
            db,
            task_id=task.id,
            approver_id=current_user.id,
            decision=TaskApprovalDecision.REJECTED,
            reason=body.reason,
        )
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except (ValueError, LookupError) as e:
        raise HTTPException(status_code=400, detail=str(e))

    old_status = task.status
    task.status = TaskStatus.IN_PROGRESS

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="approval_decided",
        old_data={"status": old_status.value},
        new_data={
            "decision": "rejected",
            "status": TaskStatus.IN_PROGRESS.value,
            "level": row.level,
            "round": row.round,
            "reason": body.reason,
        },
        user_id=current_user.id, user_email=current_user.email,
    ))

    # Notify creator + every assignee + every approver from the rejected round
    rows = await approval_svc.get_active_round(db, task.id)
    approvers = {r.approver_id for r in rows}
    recipients = {task.creator_id, *(a.user_id for a in task.assignees), *approvers}
    recipients.discard(current_user.id)

    payload = {
        "task_id": str(task.id),
        "decision": "rejected",
        "level": row.level,
        "round": row.round,
        "reason": body.reason[:240],
    }
    await _notify_approval_event(
        db, task,
        list(recipients),
        f"Topshiriq qabul qilinmadi: {task.title}",
        body.reason[:240],
        payload,
        current_user,
        notif_type=_NOTIF_APPROVAL_REJECTED,
        event_type=TASK_APPROVAL_REJECTED_EVENT,
    )

    await db.commit()

    await publish_task_status_changed(
        task_id=str(task.id),
        old_status=old_status.value,
        new_status=TaskStatus.IN_PROGRESS.value,
        changed_by=str(current_user.id),
        dept_id=str(task.department_id) if task.department_id else None,
    )

    await db.refresh(row)
    return TaskApprovalOut.model_validate(row)


@router.post("/{task_id}/status", response_model=TaskOut)
async def update_status(
    task_id: UUID,
    body: TaskStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)
    is_supervisor = any(row.user_id == current_user.id for row in task.supervisors)

    # An executor can do the work and hand it over without anyone ever pressing
    # "Jarayonda", so the task is still ASSIGNED when they submit for review.
    # ASSIGNED → IN_REVIEW is not a legal single hop, and rejecting it left
    # such a task permanently unclosable (most visibly for late tasks, where
    # the "Ko'rikka yuborish" action is the only way past the §7 gate). Walk
    # the legal path instead: ASSIGNED → IN_PROGRESS → IN_REVIEW.
    if body.status == TaskStatus.IN_REVIEW and task.status == TaskStatus.ASSIGNED:
        task.status = TaskStatus.IN_PROGRESS
        db.add(AuditLog(
            entity_type="task", entity_id=str(task.id),
            action="status_changed",
            old_data={"status": TaskStatus.ASSIGNED.value},
            new_data={"status": TaskStatus.IN_PROGRESS.value, "via": "implicit_before_review"},
            user_id=current_user.id, user_email=current_user.email,
        ))
        await db.flush()

    allowed = STATUS_TRANSITIONS.get(task.status, [])
    if body.status not in allowed:
        raise HTTPException(status_code=400, detail=f"Transition {task.status} → {body.status} not allowed")

    # Nazoratchi faqat tekshiruv bosqichida qaror qiladi: qaytaradi yoki
    # yakunlaydi. Nazoratchi biriktirilmagan eski topshiriqlarga bu ta'sir
    # qilmaydi.
    if is_supervisor and not (
        task.status == TaskStatus.IN_REVIEW
        and body.status in (TaskStatus.IN_PROGRESS, TaskStatus.COMPLETED)
    ):
        raise HTTPException(status_code=403, detail="Supervisor may act only during review")

    # TASK_FLOW.md §5: gate IN_REVIEW on ALL executors = COMPLETED.
    # UX (multi-executor): pushing → IN_REVIEW implicitly self-completes the
    # caller's per-executor row first. If peers are still working, that is NOT
    # an error — the caller has simply signalled "I'm done"; we short-circuit
    # with a 200 and leave Task.status at IN_PROGRESS. Only when the caller is
    # the LAST executor does the global transition to IN_REVIEW proceed. This
    # is the explicit "any assignee sends to review once all are done" flow;
    # the sole-executor case still collapses to a single click.
    if body.status == TaskStatus.IN_REVIEW and task.status != TaskStatus.IN_REVIEW:
        caller_assignee = next(
            (a for a in task.assignees if a.user_id == current_user.id),
            None,
        )
        if caller_assignee and caller_assignee.status != TaskStatus.COMPLETED:
            caller_assignee.status = TaskStatus.COMPLETED
            caller_assignee.completed_at = datetime.now(timezone.utc)
            await db.flush()
            await aggregation_svc.recompute_global_state(
                db, task.id, actor_id=current_user.id
            )
            db.add(AuditLog(
                entity_type="task", entity_id=str(task.id),
                action="assignee_status_changed",
                old_data={"user_id": str(current_user.id), "status": "implicit"},
                new_data={"user_id": str(current_user.id), "status": TaskStatus.COMPLETED.value, "via": "in_review_transition"},
                user_id=current_user.id, user_email=current_user.email,
            ))
        if not await aggregation_svc.all_executors_done(db, task.id):
            # Not the last executor — commit the self-completion and return the
            # task unchanged (still IN_PROGRESS). No 400: peers finishing later
            # is the normal path, not a client error.
            await db.commit()
            result = await db.execute(_load_task_query().where(Task.id == task_id))
            task = result.scalar_one()
            return await _attach_flow_state(db, task, TaskOut.model_validate(task))

    # TASK_FLOW.md §7 + §15: while DELAYED flag active, forward transitions
    # (→ IN_REVIEW, → COMPLETED) require either explicit
    # overdue_reason+proposed_deadline in the body OR a pending/approved
    # DeadlineChangeRequest.
    if body.status in (TaskStatus.IN_REVIEW, TaskStatus.COMPLETED) and task.status != body.status:
        # Derived rule, not just the flag row: a task whose deadline passed
        # minutes ago needs the reason too, even if the periodic job has not
        # written the row yet.
        if await overdue_svc.is_delayed(db, task):
            inline = bool(body.overdue_reason) and (body.proposed_deadline is not None)
            if not inline:
                if not await task_flow.has_pending_or_approved_deadline_request(db, task.id):
                    raise HTTPException(
                        status_code=400,
                        detail="DELAYED flag active — provide overdue_reason+proposed_deadline or open a deadline change request",
                    )

    # TASK_FLOW.md §4 + §15: creator-only completion. IN_REVIEW → COMPLETED
    # allowed only when (a) caller is the task creator (or super_admin), and
    # (b) the full approval chain is APPROVED (or no chain exists at all —
    # pre-spec legacy tasks without approval rows).
    if task.status == TaskStatus.IN_REVIEW and body.status == TaskStatus.COMPLETED:
        if current_user.id != task.creator_id and current_user.role != Role.SUPER_ADMIN and not is_supervisor:
            raise HTTPException(
                status_code=403,
                detail="Only the task creator can mark a task as completed",
            )
        chain = await approval_svc.get_active_round(db, task.id)
        if chain and not all(r.decision == TaskApprovalDecision.APPROVED for r in chain):
            raise HTTPException(
                status_code=400,
                detail="Approval chain not complete — all approvers must approve before completion",
            )

    old_status = task.status
    task.status = body.status

    if body.status == TaskStatus.COMPLETED:
        task.completed_at = datetime.now(timezone.utc)
        # TASK_FLOW.md §11: parent COMPLETED → unlock direct LOCKED children
        # whose remaining parents are all COMPLETED.
        await dependency_svc.unlock_dependents(
            db, task.id, actor_id=current_user.id
        )
        # TASK_FLOW.md §6: parent COMPLETED → auto-resolve any DEPENDENCY_OVERDUE
        # blockers raised on dependents because of this parent's prior slip.
        await task_flow.resolve_dependency_blockers_for(
            db, task.id, resolver_id=current_user.id
        )
        # projects-rl1p: cascade-complete any descendants still in IN_REVIEW.
        await _cascade_complete_descendants(
            db, task.id, actor_id=current_user.id
        )

    if body.overdue_reason:
        task.overdue_reason = body.overdue_reason
    if body.proposed_deadline:
        task.proposed_deadline = body.proposed_deadline

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="status_changed",
        old_data={"status": old_status.value},
        new_data={"status": body.status.value},
        user_id=current_user.id, user_email=current_user.email,
    ))

    # TASK_FLOW.md §9: entering IN_REVIEW snapshots a fresh approval round.
    if body.status == TaskStatus.IN_REVIEW and old_status != TaskStatus.IN_REVIEW:
        await approval_svc.start_approval_round(db, task)

    await db.commit()

    await publish_task_status_changed(
        task_id=str(task.id),
        old_status=old_status.value,
        new_status=body.status.value,
        changed_by=str(current_user.id),
        dept_id=str(task.department_id) if task.department_id else None,
    )

    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one()
    return await _attach_flow_state(db, task, TaskOut.model_validate(task))


def _can_upload_to_task(task: Task, user: User) -> bool:
    if user.role == Role.SUPER_ADMIN:
        return True
    if task.creator_id == user.id:
        return True
    return any(a.user_id == user.id for a in task.assignees)


@router.post("/form-fields/upload-sample", status_code=status.HTTP_201_CREATED)
async def upload_form_field_sample(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),  # noqa: ARG001 — auth-only gate
):
    """Upload a sample file for a task form field before the task exists.

    samaradorlik-3vu: The existing task-file endpoint (POST /tasks/{id}/files)
    requires a task to already exist. When a creator is defining form fields
    during task creation, the task does not exist yet, so sample files must be
    staged here first. The returned minio_key and filename are passed back in
    TaskFormFieldCreate.sample_file_minio_key / sample_file_name.

    The staged file is stored at `form-field-samples/{file_id}/{filename}` in
    MinIO. No DB record is created — the key is just embedded in the
    task_form_fields row when the task is later created.
    """
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {MAX_UPLOAD_BYTES} byte limit",
        )

    file_id = uuid.uuid4()
    safe_name = (file.filename or "file").replace("/", "_")[:255]
    key = f"form-field-samples/{file_id}/{safe_name}"
    put_object(key, data, file.content_type)

    return {"minio_key": key, "filename": safe_name}


@router.get("/form-fields/download-sample")
async def download_form_field_sample(
    key: str,
    filename: str,
    current_user: User = Depends(get_current_user),  # noqa: ARG001 — auth-only gate
):
    """samaradorlik-3vu: stream a form-field sample document by its MinIO key.

    Sample docs have no task_files row (staged before the task exists — see
    upload_form_field_sample above), so unlike download_task_file this can't
    authorize via a DB row. Restrict to the `form-field-samples/` prefix that
    the upload endpoint writes to, so this can't be used to fetch arbitrary
    MinIO objects by guessing a key.
    """
    if not key.startswith("form-field-samples/"):
        raise HTTPException(status_code=404)

    try:
        upstream = get_object_stream(key)
    except Exception as exc:  # noqa: BLE001 — surface as 404 to the client
        raise HTTPException(status_code=404, detail="File missing in storage") from exc

    def _iter_and_release():
        try:
            for chunk in upstream.stream(64 * 1024):
                yield chunk
        finally:
            upstream.close()
            upstream.release_conn()

    quoted = quote(filename, safe="")
    headers = {"Content-Disposition": f"inline; filename*=UTF-8''{quoted}"}
    return StreamingResponse(_iter_and_release(), headers=headers)


@router.post("/{task_id}/files", response_model=TaskFileOut, status_code=status.HTTP_201_CREATED)
async def upload_task_file(
    task_id: UUID,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Upload an attachment to a task.

    projects-q7t9.1: file lives standalone on the task; group it into a
    TaskResponse via POST /tasks/{id}/responses (executor work submission
    while in_progress). Status transitions carry no attachments.
    """
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)

    if not _can_upload_to_task(task, current_user):
        raise HTTPException(status_code=403, detail="Only assignees or creator may attach files")

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {MAX_UPLOAD_BYTES} byte limit",
        )

    file_id = uuid.uuid4()
    safe_name = (file.filename or "file").replace("/", "_")[:255]
    key = f"tasks/{task.id}/{file_id}/{safe_name}"
    put_object(key, data, file.content_type)

    row = TaskFile(
        id=file_id,
        task_id=task.id,
        user_id=current_user.id,
        minio_key=key,
        filename=safe_name,
        size_bytes=len(data),
        content_type=file.content_type,
    )
    db.add(row)
    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="file_uploaded",
        old_data={},
        new_data={"file_id": str(file_id), "filename": safe_name, "size_bytes": len(data)},
        user_id=current_user.id, user_email=current_user.email,
    ))
    await db.commit()
    await db.refresh(row)
    return TaskFileOut.model_validate(row)


@router.get("/{task_id}/files", response_model=List[TaskFileOut])
async def list_task_files(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    await _require_task_view_access(db, current_user, task_id)
    rows = await db.execute(
        select(TaskFile)
        .where(TaskFile.task_id == task_id)
        .order_by(TaskFile.created_at.desc())
    )
    return [TaskFileOut.model_validate(r) for r in rows.scalars().all()]


@router.get("/{task_id}/files/{file_id}")
async def download_task_file(
    task_id: UUID,
    file_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """projects-4q04: stream the file bytes through the API instead of
    returning a presigned MinIO URL. Internal `minio:9000` is unreachable
    from browsers/mobile, and routing through the API keeps every download
    behind the existing Bearer-token auth.
    """
    await _require_task_view_access(db, current_user, task_id)
    row = await db.get(TaskFile, file_id)
    if not row or row.task_id != task_id:
        raise HTTPException(status_code=404)

    try:
        upstream = get_object_stream(row.minio_key)
    except Exception as exc:  # noqa: BLE001 — surface as 404 to the client
        raise HTTPException(status_code=404, detail="File missing in storage") from exc

    def _iter_and_release():
        try:
            for chunk in upstream.stream(64 * 1024):
                yield chunk
        finally:
            upstream.close()
            upstream.release_conn()

    # RFC 5987 filename* handles non-ASCII names (Cyrillic/Latin-Uzbek) which
    # plain Content-Disposition can't encode safely.
    quoted = quote(row.filename, safe="")
    headers = {
        "Content-Disposition": f"inline; filename*=UTF-8''{quoted}",
    }
    if row.size_bytes:
        headers["Content-Length"] = str(row.size_bytes)
    return StreamingResponse(
        _iter_and_release(),
        media_type=row.content_type or "application/octet-stream",
        headers=headers,
    )


@router.delete("/{task_id}/files/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task_file(
    task_id: UUID,
    file_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    row = await db.get(TaskFile, file_id)
    if not row or row.task_id != task_id:
        raise HTTPException(status_code=404)
    if row.user_id != current_user.id and current_user.role != Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Only uploader can delete")

    try:
        delete_object(row.minio_key)
    except Exception:  # noqa: BLE001 — orphan object is preferable to dangling row
        pass
    await db.delete(row)
    db.add(AuditLog(
        entity_type="task", entity_id=str(task_id),
        action="file_deleted",
        old_data={"file_id": str(row.id), "filename": row.filename},
        new_data={},
        user_id=current_user.id, user_email=current_user.email,
    ))
    await db.commit()
    return None


# ---- task responses (q7t9.1) ------------------------------------------------
# Executor's work submission while task is IN_PROGRESS. Replaces the previous
# pattern of attaching comment + attachment_ids to the IN_REVIEW status
# transition. Status changes stay payload-free.


def _is_executor(task: Task, user: User) -> bool:
    return any(a.user_id == user.id for a in task.assignees)


async def _load_response_with_files(db: AsyncSession, response_id: UUID) -> TaskResponse:
    res = await db.execute(
        select(TaskResponse)
        .options(
            selectinload(TaskResponse.files),
            selectinload(TaskResponse.author),
        )
        .where(TaskResponse.id == response_id)
    )
    return res.scalar_one()


async def _walk_ancestor_chain(db: AsyncSession, leaf: Task) -> list[Task]:
    """Return [leaf, parent, grandparent, ..., root] — sequential walk with
    cycle guard so a malformed parent_task_id loop can't hang the request."""
    chain: list[Task] = [leaf]
    seen: set[UUID] = {leaf.id}
    cursor: Task | None = leaf
    while cursor and cursor.parent_task_id and cursor.parent_task_id not in seen:
        seen.add(cursor.parent_task_id)
        cursor = await db.get(Task, cursor.parent_task_id)
        if cursor is None:
            break
        chain.append(cursor)
    return chain


async def _notify_response_created_chain(
    db: AsyncSession,
    task: Task,
    response: TaskResponse,
    author: User,
    chain: list[Task],
) -> None:
    """One in-app/push per distinct creator across the ancestor chain.

    Excludes the response author so an executor who is also a chain creator
    (uncommon but possible) doesn't notify themselves.
    """
    title = f"Yangi javob: {task.title}"
    body = (response.comment or "Ijrochi javob taqdim etdi.")[:240]
    data = {
        "task_id": str(task.id),
        "response_id": str(response.id),
        "root_task_id": str(chain[-1].id),
    }
    seen: set[UUID] = set()
    for ancestor in chain:
        cid = ancestor.creator_id
        if cid == author.id or cid in seen:
            continue
        seen.add(cid)
        await notifier.publish(
            db,
            NotificationEvent(
                user_id=cid,
                notif_type=_NOTIF_TASK_RESPONSE_CREATED,
                event_type=TASK_RESPONSE_CREATED_EVENT,
                title=title,
                body=body,
                data=data,
                sender_id=author.id,
            ),
        )


@router.post(
    "/{task_id}/responses",
    response_model=TaskResponseOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_task_response(
    task_id: UUID,
    body: TaskResponseCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)

    if task.status != TaskStatus.IN_PROGRESS:
        raise HTTPException(
            status_code=400,
            detail="Responses can only be added while task is IN_PROGRESS",
        )
    if not _is_executor(task, current_user) and current_user.role != Role.SUPER_ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Only executors may submit a response",
        )

    if body.attachment_ids:
        rows = await db.execute(
            select(TaskFile.id).where(
                TaskFile.task_id == task.id,
                TaskFile.id.in_(body.attachment_ids),
            )
        )
        valid = {r[0] for r in rows.all()}
        missing = [aid for aid in body.attachment_ids if aid not in valid]
        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"attachment_ids not found on this task: {[str(m) for m in missing]}",
            )

    # samaradorlik-3vu.3: validate field_values when the task has form_fields.
    # This block is skipped entirely when task.form_fields is empty (common case)
    # so the old submission path is byte-for-byte unchanged.
    field_value_creates: list[FieldValueCreate] = body.field_values or []
    if task.form_fields:
        submitted_by_field: dict[uuid.UUID, FieldValueCreate] = {
            fv.field_id: fv for fv in field_value_creates
        }
        missing_required: list[str] = []
        for ff in task.form_fields:
            fv = submitted_by_field.get(ff.id)
            if ff.required and fv is None:
                missing_required.append(f"{ff.label} (id={ff.id})")
                continue
            if fv is None:
                continue
            from app.domains.tasks.models import TaskFormFieldType
            if ff.field_type == TaskFormFieldType.NUMBER and fv.number_value is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"Field '{ff.label}' is a NUMBER field — number_value is required",
                )
            if ff.field_type == TaskFormFieldType.FILE:
                if fv.file_id is None:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Field '{ff.label}' is a FILE field — file_id is required",
                    )
                # Verify the referenced file belongs to this task.
                file_row = await db.get(TaskFile, fv.file_id)
                if file_row is None or file_row.task_id != task.id:
                    raise HTTPException(
                        status_code=400,
                        detail=f"file_id {fv.file_id} does not belong to task {task.id}",
                    )
        if missing_required:
            raise HTTPException(
                status_code=400,
                detail=f"Missing required form fields: {missing_required}",
            )

    response = TaskResponse(
        task_id=task.id,
        author_id=current_user.id,
        comment=body.comment,
    )
    db.add(response)
    await db.flush()

    if body.attachment_ids:
        await db.execute(
            update(TaskFile)
            .where(
                TaskFile.task_id == task.id,
                TaskFile.id.in_(body.attachment_ids),
            )
            .values(response_id=response.id)
        )

    # samaradorlik-3vu.3: persist field value rows now that response.id exists.
    if task.form_fields and field_value_creates:
        field_ids_on_task = {ff.id for ff in task.form_fields}
        for fv in field_value_creates:
            if fv.field_id not in field_ids_on_task:
                # Silently skip field_values that reference fields not on this task.
                continue
            db.add(TaskFormFieldValue(
                field_id=fv.field_id,
                response_id=response.id,
                number_value=fv.number_value,
                file_id=fv.file_id,
            ))

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="response_submitted",
        old_data={},
        new_data={
            "response_id": str(response.id),
            "comment": body.comment,
            "attachment_ids": [str(a) for a in body.attachment_ids],
        },
        user_id=current_user.id, user_email=current_user.email,
    ))

    chain = await _walk_ancestor_chain(db, task)
    await _notify_response_created_chain(db, task, response, current_user, chain)

    await db.commit()

    # samaradorlik-6fo: async Gemini relevance analysis. Non-blocking — a broker
    # hiccup must not fail the submit; the response just stays relevance pending.
    try:
        from app.celery.tasks.analyze_response import analyze_response_task
        analyze_response_task.delay(str(response.id))
    except Exception as exc:  # noqa: BLE001 — best-effort enqueue
        logger.warning("relevance analysis enqueue failed for %s: %s", response.id, exc)

    root = chain[-1]
    await publish_task_response_created(
        task_id=str(task.id),
        response_id=str(response.id),
        author_id=str(current_user.id),
        dept_id=str(task.department_id) if task.department_id else None,
        root_task_id=str(root.id),
        root_creator_id=str(root.creator_id),
    )

    loaded = await _load_response_with_files(db, response.id)
    return TaskResponseOut.model_validate(loaded)


@router.get("/{task_id}/responses", response_model=List[TaskResponseOut])
async def list_task_responses(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),  # noqa: ARG001 — auth-only gate
):
    task = await db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404)
    rows = await db.execute(
        select(TaskResponse)
        .options(
            selectinload(TaskResponse.files),
            selectinload(TaskResponse.author),
        )
        .where(TaskResponse.task_id == task_id)
        .order_by(TaskResponse.created_at.asc())
    )
    return [TaskResponseOut.model_validate(r) for r in rows.scalars().all()]


@router.post(
    "/{task_id}/responses/{response_id}/reanalyze",
    response_model=TaskResponseOut,
)
async def reanalyze_task_response(
    task_id: UUID,
    response_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Reviewer-triggered manual re-run of the Gemini relevance analysis
    (samaradorlik-6fo.4). Resets the verdict to pending and re-enqueues the
    worker. Reviewer-only (creator chain / admin), independent of task status."""
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)

    response = await db.get(TaskResponse, response_id)
    if not response or response.task_id != task_id:
        raise HTTPException(status_code=404, detail="Response not found on this task")

    # Reviewer = creator chain or super-admin. Executors may not re-run.
    if task.creator_id != current_user.id and current_user.role != Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Only the reviewer may reanalyze")

    response.relevance_status = RelevanceStatus.PENDING
    response.relevance_score = None
    response.relevance_verdict = None
    response.relevance_reasoning = None
    response.analyzed_at = None
    # A stale irrelevant flag is cleared; a fresh verdict re-raises it if needed.
    await flag_svc.clear_flag(
        db, task_id=task.id, flag_type=TaskFlagType.IRRELEVANT_RESPONSE,
        resolved_by=current_user.id,
    )
    await db.commit()

    try:
        from app.celery.tasks.analyze_response import analyze_response_task
        analyze_response_task.delay(str(response.id))
    except Exception as exc:  # noqa: BLE001 — best-effort enqueue
        logger.warning("reanalyze enqueue failed for %s: %s", response.id, exc)

    loaded = await _load_response_with_files(db, response.id)
    return TaskResponseOut.model_validate(loaded)


# projects-2jnn.1: free-form comment thread between executors and creator chain.
# Append-only — edit/delete intentionally omitted (audit trail).
def _can_access_task_comments(task: Task, user: User) -> bool:
    if user.role == Role.SUPER_ADMIN:
        return True
    if task.creator_id == user.id:
        return True
    return _is_executor(task, user)


def _build_comment_out(comment: TaskComment) -> TaskCommentOut:
    return TaskCommentOut(
        id=comment.id,
        task_id=comment.task_id,
        user_id=comment.user_id,
        author=AuthorRef(id=comment.user.id, full_name=comment.user.full_name),
        content=comment.content,
        created_at=comment.created_at,
        edited_at=comment.edited_at,
    )


def _ensure_within_edit_window(comment: TaskComment) -> None:
    """projects-lpsi: 410 once the edit/delete window has elapsed.

    `created_at` is timezone-aware (DateTime(timezone=True)); compare in UTC.
    Outside the window the comment is locked — author owns the fix-typo
    affordance, not perpetual revisionism.
    """
    age = datetime.now(timezone.utc) - comment.created_at
    if age > _COMMENT_EDIT_WINDOW:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Edit/delete window has expired",
        )


async def _notify_comment_created(
    db: AsyncSession,
    task: Task,
    comment: TaskComment,
    author: User,
) -> None:
    """projects-2jnn.2: fan out one in-app/push per distinct participant.

    Recipients = task.creator ∪ task.assignees ∪ prior commenters, minus
    the comment author. One row per distinct user_id.
    """
    prior = await db.execute(
        select(TaskComment.user_id)
        .where(TaskComment.task_id == task.id, TaskComment.id != comment.id)
        .distinct()
    )
    recipients: set[UUID] = {task.creator_id}
    recipients.update(a.user_id for a in task.assignees)
    recipients.update(prior.scalars().all())
    recipients.discard(author.id)
    if not recipients:
        return

    title = f"Yangi izoh: {task.title}"
    body = comment.content[:240]
    data = {
        "task_id": str(task.id),
        "comment_id": str(comment.id),
    }
    for uid in recipients:
        await notifier.publish(
            db,
            NotificationEvent(
                user_id=uid,
                notif_type=_NOTIF_NEW_COMMENT,
                event_type=TASK_COMMENT_CREATED_EVENT,
                title=title,
                body=body,
                data=data,
                sender_id=author.id,
            ),
        )


@router.post(
    "/{task_id}/comments",
    response_model=TaskCommentOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_task_comment(
    task_id: UUID,
    body: TaskCommentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)
    if not _can_access_task_comments(task, current_user):
        raise HTTPException(status_code=403, detail="Not a participant of this task")

    comment = TaskComment(
        task_id=task.id,
        user_id=current_user.id,
        content=body.content,
    )
    db.add(comment)
    await db.flush()

    await _notify_comment_created(db, task, comment, current_user)

    await db.commit()

    await publish_task_comment_created(
        task_id=str(task.id),
        comment_id=str(comment.id),
        author_id=str(current_user.id),
        dept_id=str(task.department_id) if task.department_id else None,
        creator_id=str(task.creator_id),
    )

    loaded = await db.execute(
        select(TaskComment)
        .options(selectinload(TaskComment.user))
        .where(TaskComment.id == comment.id)
    )
    return _build_comment_out(loaded.scalar_one())


@router.get("/{task_id}/comments", response_model=TaskCommentListOut)
async def list_task_comments(
    task_id: UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)
    if not _can_access_task_comments(task, current_user):
        raise HTTPException(status_code=403, detail="Not a participant of this task")

    total_row = await db.execute(
        select(func.count()).select_from(TaskComment).where(TaskComment.task_id == task_id)
    )
    total = int(total_row.scalar() or 0)

    rows = await db.execute(
        select(TaskComment)
        .options(selectinload(TaskComment.user))
        .where(TaskComment.task_id == task_id)
        .order_by(TaskComment.created_at.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    data = [_build_comment_out(c) for c in rows.scalars().all()]
    return TaskCommentListOut(total=total, page=page, page_size=page_size, data=data)


# projects-lpsi: edit/delete own comment within the window.
# Authz: only the author. SUPER_ADMIN bypass intentionally omitted — admin
# moderation is a separate concern (file followup if product asks).
@router.patch(
    "/{task_id}/comments/{comment_id}",
    response_model=TaskCommentOut,
)
async def update_task_comment(
    task_id: UUID,
    comment_id: UUID,
    body: TaskCommentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    res = await db.execute(
        select(TaskComment)
        .options(selectinload(TaskComment.user))
        .where(TaskComment.id == comment_id, TaskComment.task_id == task_id)
    )
    comment = res.scalar_one_or_none()
    if not comment:
        raise HTTPException(status_code=404)
    if comment.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not the comment author")
    _ensure_within_edit_window(comment)

    new_content = body.content.strip()
    if not new_content:
        raise HTTPException(status_code=422, detail="Empty content")
    if new_content == comment.content:
        return _build_comment_out(comment)

    comment.content = new_content
    comment.edited_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(comment, ["user"])

    await publish_task_comment_updated(
        task_id=str(task_id),
        comment_id=str(comment.id),
        author_id=str(current_user.id),
    )
    return _build_comment_out(comment)


@router.delete(
    "/{task_id}/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_task_comment(
    task_id: UUID,
    comment_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    res = await db.execute(
        select(TaskComment).where(
            TaskComment.id == comment_id,
            TaskComment.task_id == task_id,
        )
    )
    comment = res.scalar_one_or_none()
    if not comment:
        raise HTTPException(status_code=404)
    if comment.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not the comment author")
    _ensure_within_edit_window(comment)

    await db.delete(comment)
    await db.commit()

    await publish_task_comment_deleted(
        task_id=str(task_id),
        comment_id=str(comment_id),
        deleted_by=str(current_user.id),
    )
    return None


@router.post("/{task_id}/assignees/{user_id}/status", response_model=TaskOut)
async def update_assignee_status(
    task_id: UUID,
    user_id: UUID,
    body: AssigneeStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Executor self-updates per-executor state — TASK_FLOW.md §5.

    Allowed callers: the assignee themselves, the task creator, or
    SUPER_ADMIN. Recomputes the BLOCKED sub-state flag on the parent task
    after the change. Does NOT mutate Task.status — global transitions go
    through /tasks/{id}/status.
    """
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)

    target = next((a for a in task.assignees if a.user_id == user_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Assignee not found")

    is_self = current_user.id == user_id
    is_creator = current_user.id == task.creator_id
    is_admin = current_user.role == Role.SUPER_ADMIN
    if not (is_self or is_creator or is_admin):
        raise HTTPException(
            status_code=403,
            detail="Only the assignee, the task creator, or SUPER_ADMIN can update executor state",
        )

    old_status = target.status
    if old_status == body.status:
        out = TaskOut.model_validate(task)
        return await _attach_flow_state(db, task, out)

    target.status = body.status
    if body.status == TaskStatus.COMPLETED:
        target.completed_at = datetime.now(timezone.utc)
    elif old_status == TaskStatus.COMPLETED:
        target.completed_at = None

    await db.flush()
    await aggregation_svc.recompute_global_state(
        db, task.id, actor_id=current_user.id
    )

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="assignee_status_changed",
        old_data={"user_id": str(user_id), "status": old_status.value},
        new_data={"user_id": str(user_id), "status": body.status.value},
        user_id=current_user.id, user_email=current_user.email,
    ))

    # TASK_FLOW.md §5: "Men bajardim" from the LAST remaining executor closes
    # the work, so the task moves itself to IN_REVIEW and opens the approval
    # round — otherwise it sat in IN_PROGRESS with every executor done and the
    # creator had nothing to approve. While peers are still working nothing
    # happens here, which is the existing gate.
    #
    # A DELAYED task is deliberately excluded: TASK_FLOW.md §7 requires an
    # overdue reason with the forward transition, and that can only come from
    # the explicit "Ko'rikka yuborish" action.
    auto_review = (
        body.status == TaskStatus.COMPLETED
        and task.status in (TaskStatus.ASSIGNED, TaskStatus.IN_PROGRESS)
        and await aggregation_svc.all_executors_done(db, task.id)
        and not await overdue_svc.is_delayed(db, task)
    )
    old_task_status = task.status
    if auto_review:
        # ASSIGNED → IN_REVIEW is not a legal single hop (STATUS_TRANSITIONS),
        # and an executor can finish without anyone flipping the task to
        # IN_PROGRESS first, so walk the legal path.
        task.status = TaskStatus.IN_REVIEW
        await approval_svc.start_approval_round(db, task)
        db.add(AuditLog(
            entity_type="task", entity_id=str(task.id),
            action="status_changed",
            old_data={"status": old_task_status.value},
            new_data={"status": TaskStatus.IN_REVIEW.value, "via": "last_executor_completed"},
            user_id=current_user.id, user_email=current_user.email,
        ))

    await db.commit()

    if auto_review:
        await publish_task_status_changed(
            task_id=str(task.id),
            old_status=old_task_status.value,
            new_status=TaskStatus.IN_REVIEW.value,
            changed_by=str(current_user.id),
            dept_id=str(task.department_id) if task.department_id else None,
        )

    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one()
    return await _attach_flow_state(db, task, TaskOut.model_validate(task))


# ---------------------------------------------------------------------------
# Review wizard — samaradorlik-hpj (EW-2)
# ---------------------------------------------------------------------------


def _remaining_hours(deadline: datetime | None, now: datetime) -> float | None:
    """Hours left until `deadline`; None when the task has no deadline.

    Naive datetimes are treated as UTC — the same normalisation create_task
    applies, so a client that posted a bare wall-clock deadline does not blow
    up the subtraction here.
    """
    if deadline is None:
        return None
    dl = deadline if deadline.tzinfo else deadline.replace(tzinfo=timezone.utc)
    return (dl - now).total_seconds() / 3600


@router.post("/{task_id}/review", response_model=TaskReviewOut)
async def submit_task_review(
    task_id: UUID,
    body: TaskReviewSubmit,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Executor completes the review wizard for their own assignment.

    Writes effort_estimate + acks + reviewed_at on the caller's TaskAssignee
    row. Only the assignee may review — the estimate is that executor's own
    sizing, so neither the creator nor an admin can submit it for them.

    Two side effects:
    - `requested_deadline` set → a PENDING DeadlineChangeRequest is created
      through the existing deadline_requests flow (approvers notified); the
      task deadline itself is untouched until someone approves.
    - impossible plan (estimate upper bound >= time left to the deadline) →
      an immediate warning notification, so the executor does not wait for
      the watchdog tick to learn the task cannot fit as sized.
    """
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    assignee = next(
        (a for a in task.assignees if a.user_id == current_user.id), None
    )
    if assignee is None:
        raise HTTPException(
            status_code=403,
            detail="Only an assignee can submit the review for their own assignment",
        )
    if task.status in (
        TaskStatus.COMPLETED,
        TaskStatus.CANCELLED,
        TaskStatus.ARCHIVED,
    ):
        raise HTTPException(
            status_code=400, detail="Cannot review a closed task"
        )

    now = datetime.now(timezone.utc)
    old = {
        "effort_estimate": assignee.effort_estimate.value
        if assignee.effort_estimate
        else None,
        "reviewed_at": assignee.reviewed_at.isoformat()
        if assignee.reviewed_at
        else None,
    }

    assignee.effort_estimate = body.estimate
    assignee.priority_ack = body.priority_ack
    assignee.deadline_ack = body.deadline_ack
    assignee.reviewed_at = now

    # Deadline-change branch routes into the existing deadline_requests
    # domain rather than duplicating its approval flow here.
    deadline_request_id: UUID | None = None
    if body.requested_deadline is not None:
        from app.domains.deadline_requests.models import (
            DeadlineChangeRequest,
            DeadlineRequestStatus,
        )
        from app.domains.deadline_requests.service import notify_approvers

        existing = await db.execute(
            select(DeadlineChangeRequest).where(
                DeadlineChangeRequest.task_id == task.id,
                DeadlineChangeRequest.status == DeadlineRequestStatus.PENDING,
            )
        )
        pending = existing.scalar_one_or_none()
        if pending is not None:
            # One open request per task — mirrors the constraint the
            # deadline-request endpoint enforces.
            deadline_request_id = pending.id
        else:
            req = DeadlineChangeRequest(
                task_id=task.id,
                proposer_id=current_user.id,
                old_deadline=task.deadline,
                new_deadline=body.requested_deadline,
                reason=body.deadline_reason,
                status=DeadlineRequestStatus.PENDING,
            )
            db.add(req)
            await db.flush()
            deadline_request_id = req.id
            task.proposed_deadline = body.requested_deadline
            await notify_approvers(db, task, req, current_user)

    # Impossible-plan catch: does the estimate still fit what is left?
    remaining = _remaining_hours(task.deadline, now)
    upper_bound = effort_upper_bound_hours(body.estimate)
    exceeds = (
        remaining is not None
        and upper_bound is not None
        and upper_bound >= remaining
    )

    db.add(AuditLog(
        entity_type="task",
        entity_id=str(task.id),
        action="assignee_reviewed",
        old_data=old,
        new_data={
            "user_id": str(current_user.id),
            "effort_estimate": body.estimate.value,
            "priority_ack": body.priority_ack,
            "deadline_ack": body.deadline_ack,
            "deadline_request_id": str(deadline_request_id)
            if deadline_request_id
            else None,
            "estimate_exceeds_deadline": exceeds,
        },
        user_id=current_user.id,
        user_email=current_user.email,
    ))

    await db.flush()

    if exceeds:
        await notifier.publish(
            db,
            NotificationEvent(
                user_id=current_user.id,
                notif_type=_NOTIF_TASK_ESTIMATE_EXCEEDS_DEADLINE,
                event_type=TASK_ESTIMATE_EXCEEDS_DEADLINE_EVENT,
                title=f"Baholash muddatga sig'maydi: {task.title}",
                body=(
                    f"Sizning baholashingiz ({body.estimate.value}) qolgan "
                    "vaqtdan uzunroq. Darhol boshlang yoki muddatni "
                    "o'zgartirishni so'rang."
                )[:240],
                data={
                    "task_id": str(task.id),
                    "estimate": body.estimate.value,
                    "estimate_upper_bound_hours": upper_bound,
                    "remaining_hours": round(remaining, 2),
                },
            ),
        )

    await db.commit()

    return TaskReviewOut(
        task_id=task.id,
        user_id=current_user.id,
        effort_estimate=body.estimate,
        reviewed_at=now,
        priority_ack=body.priority_ack,
        deadline_ack=body.deadline_ack,
        deadline_request_id=deadline_request_id,
        estimate_exceeds_deadline=exceeds,
    )


# ---------------------------------------------------------------------------
# Task history — read + admin grant management
# ---------------------------------------------------------------------------


async def _task_exists(db: AsyncSession, task_id: UUID) -> bool:
    r = await db.execute(select(Task.id).where(Task.id == task_id))
    return r.scalar_one_or_none() is not None


async def _can_view_task_history(db: AsyncSession, user: User, task_id: UUID) -> bool:
    if user.role == Role.SUPER_ADMIN:
        return True
    # projects-g8yb: a global grant on the user OR their role unlocks history
    # for every task — admin uses this to give selected staff system-wide
    # audit access without per-task bookkeeping. Per-task grants below stay
    # as the narrow override path for task creators.
    from app.domains.tasks.models import TaskHistoryGlobalGrant

    global_stmt = (
        select(TaskHistoryGlobalGrant.id)
        .where(
            or_(
                and_(
                    TaskHistoryGlobalGrant.grantee_type == GranteeType.USER,
                    TaskHistoryGlobalGrant.grantee_id == str(user.id),
                ),
                and_(
                    TaskHistoryGlobalGrant.grantee_type == GranteeType.ROLE,
                    TaskHistoryGlobalGrant.grantee_id == user.role.value,
                ),
            )
        )
        .limit(1)
    )
    if (await db.execute(global_stmt)).scalar_one_or_none() is not None:
        return True

    stmt = (
        select(TaskHistoryGrant.id)
        .where(
            TaskHistoryGrant.task_id == task_id,
            or_(
                and_(
                    TaskHistoryGrant.grantee_type == GranteeType.USER,
                    TaskHistoryGrant.grantee_id == str(user.id),
                ),
                and_(
                    TaskHistoryGrant.grantee_type == GranteeType.ROLE,
                    TaskHistoryGrant.grantee_id == user.role.value,
                ),
            ),
        )
        .limit(1)
    )
    r = await db.execute(stmt)
    return r.scalar_one_or_none() is not None


@router.get("/{task_id}/history", response_model=List[TaskHistoryEntryOut])
async def get_task_history(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not await _task_exists(db, task_id):
        raise HTTPException(status_code=404)
    if not await _can_view_task_history(db, current_user, task_id):
        raise HTTPException(status_code=403, detail="Task history access not granted")

    rows = await db.execute(
        select(AuditLog)
        .where(AuditLog.entity_type == "task", AuditLog.entity_id == str(task_id))
        .order_by(AuditLog.created_at.desc())
    )
    return [TaskHistoryEntryOut.model_validate(r) for r in rows.scalars().all()]


@router.get("/{task_id}/history/can-view", response_model=TaskHistoryCanViewOut)
async def can_view_task_history(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not await _task_exists(db, task_id):
        raise HTTPException(status_code=404)
    is_admin = current_user.role == Role.SUPER_ADMIN
    return TaskHistoryCanViewOut(
        can_view=await _can_view_task_history(db, current_user, task_id),
        is_admin=is_admin,
    )


def _require_super_admin(user: User) -> None:
    if user.role != Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="SUPER_ADMIN only")


async def _serialize_grant(db: AsyncSession, grant: TaskHistoryGrant) -> TaskHistoryGrantOut:
    granter = await db.execute(select(User).where(User.id == grant.granted_by))
    u = granter.scalar_one_or_none()
    return TaskHistoryGrantOut(
        id=grant.id,
        task_id=grant.task_id,
        grantee_type=grant.grantee_type,
        grantee_id=grant.grantee_id,
        granted_by=grant.granted_by,
        granter_email=u.email if u else None,
        granter_name=u.full_name if u else None,
        granted_at=grant.granted_at,
    )


@router.get("/{task_id}/history/grants", response_model=List[TaskHistoryGrantOut])
async def list_task_history_grants(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_super_admin(current_user)
    if not await _task_exists(db, task_id):
        raise HTTPException(status_code=404)

    rows = await db.execute(
        select(TaskHistoryGrant)
        .where(TaskHistoryGrant.task_id == task_id)
        .order_by(TaskHistoryGrant.granted_at.desc())
    )
    grants = rows.scalars().all()
    return [await _serialize_grant(db, g) for g in grants]


@router.post(
    "/{task_id}/history/grants",
    response_model=TaskHistoryGrantOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_task_history_grant(
    task_id: UUID,
    body: TaskHistoryGrantCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_super_admin(current_user)
    if not await _task_exists(db, task_id):
        raise HTTPException(status_code=404)

    grantee_id = body.grantee_id.strip()
    if body.grantee_type == GranteeType.USER:
        try:
            uid = UUID(grantee_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="grantee_id must be a user UUID")
        exists = await db.execute(select(User.id).where(User.id == uid))
        if exists.scalar_one_or_none() is None:
            raise HTTPException(status_code=400, detail="User not found")
    else:
        if grantee_id not in {r.value for r in Role}:
            raise HTTPException(status_code=400, detail="Invalid role value")

    existing = await db.execute(
        select(TaskHistoryGrant).where(
            TaskHistoryGrant.task_id == task_id,
            TaskHistoryGrant.grantee_type == body.grantee_type,
            TaskHistoryGrant.grantee_id == grantee_id,
        )
    )
    grant = existing.scalar_one_or_none()
    if grant is None:
        grant = TaskHistoryGrant(
            task_id=task_id,
            grantee_type=body.grantee_type,
            grantee_id=grantee_id,
            granted_by=current_user.id,
        )
        db.add(grant)
        db.add(
            AuditLog(
                entity_type="task",
                entity_id=str(task_id),
                action="history_grant_added",
                new_data={
                    "grantee_type": body.grantee_type.value,
                    "grantee_id": grantee_id,
                },
                user_id=current_user.id,
                user_email=current_user.email,
            )
        )
        await db.commit()
        await db.refresh(grant)
    return await _serialize_grant(db, grant)


@router.delete(
    "/{task_id}/history/grants/{grant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_task_history_grant(
    task_id: UUID,
    grant_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_super_admin(current_user)

    row = await db.execute(
        select(TaskHistoryGrant).where(
            TaskHistoryGrant.id == grant_id,
            TaskHistoryGrant.task_id == task_id,
        )
    )
    grant = row.scalar_one_or_none()
    if grant is None:
        raise HTTPException(status_code=404)

    snapshot = {
        "grantee_type": grant.grantee_type.value,
        "grantee_id": grant.grantee_id,
    }
    await db.delete(grant)
    db.add(
        AuditLog(
            entity_type="task",
            entity_id=str(task_id),
            action="history_grant_revoked",
            old_data=snapshot,
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )
    await db.commit()


# ---------------------------------------------------------------------------
# Executor removal requests — TASK_FLOW.md §8
# ---------------------------------------------------------------------------


EXECUTOR_REMOVAL_REQUESTED_EVENT = "task.executor_removal_requested"
EXECUTOR_REMOVAL_DECIDED_EVENT = "task.executor_removal_decided"


async def _notify_removal_event(
    db: AsyncSession,
    *,
    recipient_ids: list[UUID],
    title: str,
    body_text: str,
    payload: dict,
    event_type: str,
    sender: User,
) -> None:
    if not recipient_ids:
        return
    for uid in recipient_ids:
        await notifier.publish(
            db,
            NotificationEvent(
                user_id=uid,
                notif_type=_NOTIF_TASK_STATUS_CHANGED,
                event_type=event_type,
                title=title,
                body=body_text,
                data=payload,
                sender_id=sender.id,
            ),
        )


@router.post(
    "/{task_id}/removal-request",
    response_model=ExecutorRemovalRequestOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_executor_removal_request(
    task_id: UUID,
    body: ExecutorRemovalRequestCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Executor files a removal request for themselves on a task.

    Caller must already be an assignee. Task must not be terminal. Only
    one PENDING request per (task, executor) at any time.
    """
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)

    try:
        row = await removal_svc.create_request(
            db, task=task, executor_id=current_user.id, reason=body.reason,
        )
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="executor_removal_requested",
        new_data={
            "request_id": str(row.id),
            "executor_id": str(current_user.id),
            "reason": body.reason,
        },
        user_id=current_user.id, user_email=current_user.email,
    ))

    payload = {
        "task_id": str(task.id),
        "request_id": str(row.id),
        "executor_id": str(current_user.id),
        "reason": body.reason[:240],
    }
    await _notify_removal_event(
        db,
        recipient_ids=[task.creator_id] if task.creator_id != current_user.id else [],
        title=f"Ijrochi olib tashlash so'rovi: {task.title}",
        body_text=body.reason[:240],
        payload=payload,
        event_type=EXECUTOR_REMOVAL_REQUESTED_EVENT,
        sender=current_user,
    )

    await db.commit()
    await db.refresh(row)
    return ExecutorRemovalRequestOut.model_validate(row)


@router.get(
    "/{task_id}/removal-requests",
    response_model=List[ExecutorRemovalRequestOut],
)
async def list_executor_removal_requests(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List removal requests for a task. Visible to creator, any assignee, or SUPER_ADMIN."""
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)

    is_creator = current_user.id == task.creator_id
    is_assignee = any(a.user_id == current_user.id for a in task.assignees)
    is_admin = current_user.role == Role.SUPER_ADMIN
    if not (is_creator or is_assignee or is_admin):
        raise HTTPException(status_code=403, detail="Permission denied")

    rows = await db.execute(
        select(ExecutorRemovalRequest)
        .where(ExecutorRemovalRequest.task_id == task_id)
        .order_by(ExecutorRemovalRequest.created_at.desc())
    )
    return [ExecutorRemovalRequestOut.model_validate(r) for r in rows.scalars().all()]


removal_router = APIRouter(prefix="/removal-requests", tags=["removal-requests"])


@removal_router.get("", response_model=List[ExecutorRemovalRequestOut])
async def list_all_executor_removal_requests(
    status_filter: ExecutorRemovalRequestStatus | None = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Global removal-request feed for admin / approver dashboards.

    Visibility:
      - SUPER_ADMIN sees everything
      - RAHBAR / BO'LIM_BOSHLIGHI see requests on tasks they created
      - Other roles get an empty list

    The PENDING-only filter is the typical admin-page query but the
    parameter is open so we can also surface decided history.
    """
    q = select(ExecutorRemovalRequest)
    if status_filter is not None:
        q = q.where(ExecutorRemovalRequest.status == status_filter)

    if current_user.role == Role.SUPER_ADMIN:
        pass
    elif current_user.role in (Role.RAHBAR, Role.BOLIM_BOSHLIGHI):
        q = q.where(
            ExecutorRemovalRequest.task_id.in_(
                select(Task.id).where(Task.creator_id == current_user.id)
            )
        )
    else:
        return []

    rows = await db.execute(q.order_by(ExecutorRemovalRequest.created_at.desc()))
    return [ExecutorRemovalRequestOut.model_validate(r) for r in rows.scalars().all()]


async def _load_removal_request(
    db: AsyncSession, request_id: UUID
) -> tuple[ExecutorRemovalRequest, Task]:
    r = await db.execute(
        select(ExecutorRemovalRequest).where(ExecutorRemovalRequest.id == request_id)
    )
    req = r.scalar_one_or_none()
    if req is None:
        raise HTTPException(status_code=404)
    t = await db.execute(_load_task_query().where(Task.id == req.task_id))
    task = t.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task missing")
    return req, task


@removal_router.get("/{request_id}", response_model=ExecutorRemovalRequestOut)
async def get_executor_removal_request(
    request_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    req, task = await _load_removal_request(db, request_id)
    is_creator = current_user.id == task.creator_id
    is_executor = current_user.id == req.executor_id
    is_admin = current_user.role == Role.SUPER_ADMIN
    if not (is_creator or is_executor or is_admin):
        raise HTTPException(status_code=403, detail="Permission denied")
    return ExecutorRemovalRequestOut.model_validate(req)


@removal_router.post("/{request_id}/approve", response_model=ExecutorRemovalRequestOut)
async def approve_executor_removal_request(
    request_id: UUID,
    body: ExecutorRemovalDecision,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Creator approves: drops the TaskAssignee, recomputes BLOCKED flag,
    notifies the removed executor + remaining assignees."""
    req, task = await _load_removal_request(db, request_id)
    if current_user.id != task.creator_id and current_user.role != Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Only the task creator can decide removal requests")

    executor_id = req.executor_id
    try:
        await removal_svc.approve(
            db, request=req, decider_id=current_user.id,
            decision_reason=body.decision_reason,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="executor_removal_approved",
        new_data={
            "request_id": str(req.id),
            "executor_id": str(executor_id),
            "decision_reason": body.decision_reason,
        },
        user_id=current_user.id, user_email=current_user.email,
    ))

    # Reload task with fresh assignee list for notification fan-out
    result = await db.execute(_load_task_query().where(Task.id == task.id))
    task = result.scalar_one()
    remaining_ids = [a.user_id for a in task.assignees]
    payload = {
        "task_id": str(task.id),
        "request_id": str(req.id),
        "executor_id": str(executor_id),
        "decision": "approved",
    }
    recipients = list({executor_id, *remaining_ids} - {current_user.id})
    await _notify_removal_event(
        db,
        recipient_ids=recipients,
        title=f"Ijrochi topshiriqdan olib tashlandi: {task.title}",
        body_text=(body.decision_reason or "")[:240],
        payload=payload,
        event_type=EXECUTOR_REMOVAL_DECIDED_EVENT,
        sender=current_user,
    )

    await db.commit()
    await db.refresh(req)
    return ExecutorRemovalRequestOut.model_validate(req)


@removal_router.post("/{request_id}/reject", response_model=ExecutorRemovalRequestOut)
async def reject_executor_removal_request(
    request_id: UUID,
    body: ExecutorRemovalDecision,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Creator rejects: assignment stays intact. decision_reason required."""
    if not body.decision_reason or len(body.decision_reason.strip()) < 3:
        raise HTTPException(status_code=400, detail="decision_reason required (min 3 chars)")

    req, task = await _load_removal_request(db, request_id)
    if current_user.id != task.creator_id and current_user.role != Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Only the task creator can decide removal requests")

    try:
        await removal_svc.reject(
            db, request=req, decider_id=current_user.id,
            decision_reason=body.decision_reason,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="executor_removal_rejected",
        new_data={
            "request_id": str(req.id),
            "executor_id": str(req.executor_id),
            "decision_reason": body.decision_reason,
        },
        user_id=current_user.id, user_email=current_user.email,
    ))

    payload = {
        "task_id": str(task.id),
        "request_id": str(req.id),
        "executor_id": str(req.executor_id),
        "decision": "rejected",
        "reason": body.decision_reason[:240],
    }
    await _notify_removal_event(
        db,
        recipient_ids=[req.executor_id] if req.executor_id != current_user.id else [],
        title=f"Olib tashlash so'rovi rad etildi: {task.title}",
        body_text=body.decision_reason[:240],
        payload=payload,
        event_type=EXECUTOR_REMOVAL_DECIDED_EVENT,
        sender=current_user,
    )

    await db.commit()
    await db.refresh(req)
    return ExecutorRemovalRequestOut.model_validate(req)


@removal_router.post("/{request_id}/cancel", response_model=ExecutorRemovalRequestOut)
async def cancel_executor_removal_request(
    request_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Executor withdraws their own pending removal request."""
    req, task = await _load_removal_request(db, request_id)
    try:
        await removal_svc.cancel(db, request=req, actor_id=current_user.id)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="executor_removal_cancelled",
        new_data={"request_id": str(req.id), "executor_id": str(req.executor_id)},
        user_id=current_user.id, user_email=current_user.email,
    ))
    await db.commit()
    await db.refresh(req)
    return ExecutorRemovalRequestOut.model_validate(req)


# ---- projects-rl1p: hierarchical task helpers ------------------------------


@router.get("/{task_id}/children", response_model=List[TaskChildOut])
async def list_task_children(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),  # noqa: ARG001 — auth-only gate
):
    """Direct children of `task_id` (one level), ordered by created_at."""
    rows = (
        await db.execute(
            select(Task)
            .options(selectinload(Task.assignees))
            .where(Task.parent_task_id == task_id)
            .order_by(Task.created_at.asc())
        )
    ).scalars().all()
    return [
        TaskChildOut(
            id=t.id,
            title=t.title,
            status=t.status,
            creator_id=t.creator_id,
            deadline=t.deadline,
            assignee_ids=[a.user_id for a in t.assignees],
        )
        for t in rows
    ]


@router.get("/{task_id}/descendants", response_model=List[TaskDescendantOut])
async def list_task_descendants(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),  # noqa: ARG001 — auth-only gate
):
    """Full descendant subtree of `task_id` (recursive). projects-r4x6: backs
    the hierarchy drill-down for ancestors who do not see deeper sub-tasks in
    their flat list. Returned flat with parent_task_id so the client rebuilds
    the tree."""
    anchor = (
        select(Task.id.label("id"))
        .where(Task.parent_task_id == task_id)
    )
    cte = anchor.cte(name="task_descendants", recursive=True)
    step = select(Task.id).join(cte, Task.parent_task_id == cte.c.id)
    cte = cte.union_all(step)

    id_rows = (await db.execute(select(cte.c.id))).all()
    ids = [r[0] for r in id_rows]
    if not ids:
        return []
    rows = (
        await db.execute(
            select(Task)
            .options(selectinload(Task.assignees))
            .where(Task.id.in_(ids))
            .order_by(Task.created_at.asc())
        )
    ).scalars().all()
    return [
        TaskDescendantOut(
            id=t.id,
            title=t.title,
            status=t.status,
            creator_id=t.creator_id,
            parent_task_id=t.parent_task_id,
            deadline=t.deadline,
            assignee_ids=[a.user_id for a in t.assignees],
        )
        for t in rows
    ]


async def _is_in_creator_chain(db: AsyncSession, task: Task, user: User) -> bool:
    """projects-xehn: caller is a creator anywhere on the ancestor chain
    rooted at `task` (inclusive). SUPER_ADMIN bypasses the walk."""
    if user.role == Role.SUPER_ADMIN:
        return True
    current: Task | None = task
    seen: set[UUID] = set()
    while current is not None and current.id not in seen:
        seen.add(current.id)
        if current.creator_id == user.id:
            return True
        if current.parent_task_id is None:
            break
        current = await db.get(Task, current.parent_task_id)
    return False


@router.get(
    "/{task_id}/descendant-responses",
    response_model=List[DescendantTaskResponseOut],
)
async def list_descendant_task_responses(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """projects-xehn: surface every TaskResponse from `task_id`'s descendant
    subtree so the root creator can review work product without drilling
    into each sub-task. Excludes responses on `task_id` itself — those are
    served by GET /tasks/{id}/responses. Auth: caller must be a creator
    anywhere on the ancestor chain (inclusive) or SUPER_ADMIN."""
    task = await db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404)
    if not await _is_in_creator_chain(db, task, current_user):
        raise HTTPException(status_code=403)

    anchor = (
        select(
            Task.id.label("id"),
            Task.title.label("title"),
            Task.parent_task_id.label("parent_task_id"),
            func.cast(1, Integer).label("depth"),
        )
        .where(Task.parent_task_id == task_id)
    )
    cte = anchor.cte(name="task_descendants_with_depth", recursive=True)
    step = select(
        Task.id,
        Task.title,
        Task.parent_task_id,
        (cte.c.depth + 1).label("depth"),
    ).join(cte, Task.parent_task_id == cte.c.id)
    cte = cte.union_all(step)

    rows = (await db.execute(
        select(cte.c.id, cte.c.title, cte.c.depth)
    )).all()
    if not rows:
        return []
    sub_task_meta = {r.id: (r.title, r.depth) for r in rows}

    responses = (await db.execute(
        select(TaskResponse)
        .options(
            selectinload(TaskResponse.files),
            selectinload(TaskResponse.author),
        )
        .where(TaskResponse.task_id.in_(sub_task_meta.keys()))
        .order_by(TaskResponse.task_id, TaskResponse.created_at.asc())
    )).scalars().all()

    out: list[DescendantTaskResponseOut] = []
    for r in responses:
        title, depth = sub_task_meta[r.task_id]
        out.append(DescendantTaskResponseOut(
            id=r.id,
            task_id=r.task_id,
            author_id=r.author_id,
            author=AuthorRef.model_validate(r.author),
            comment=r.comment,
            created_at=r.created_at,
            files=[TaskFileOut.model_validate(f) for f in r.files],
            sub_task=SubTaskRef(id=r.task_id, title=title, depth=depth),
        ))
    return out


@router.get("/{task_id}/ancestors", response_model=List[TaskAncestorOut])
async def list_task_ancestors(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),  # noqa: ARG001 — auth-only gate
):
    """Walk parent_task_id upwards. Returns root → ... → parent → current."""
    chain: list[Task] = []
    current_id: UUID | None = task_id
    seen: set[UUID] = set()
    while current_id is not None and current_id not in seen:
        seen.add(current_id)
        t = await db.get(Task, current_id)
        if t is None:
            break
        chain.append(t)
        current_id = t.parent_task_id
    chain.reverse()
    return [
        TaskAncestorOut(
            id=t.id,
            title=t.title,
            status=t.status,
            creator_id=t.creator_id,
            deadline=t.deadline,
        )
        for t in chain
    ]
