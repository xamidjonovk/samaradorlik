from datetime import datetime, timezone
from typing import List
import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.notifications.models import (
    Notification,
    NotificationChannel,
    NotificationSendLog,
    NotificationSendSource,
    NotificationType,
)
from app.domains.notifications.service import enqueue_push
from app.domains.tasks.events import (
    publish_task_created,
    publish_task_status_changed,
)
from app.domains.tasks.models import (
    GranteeType,
    STATUS_TRANSITIONS,
    Task,
    TaskAssignee,
    TaskDependency,
    TaskHistoryGrant,
    TaskStatus,
    TaskType,
)
from app.domains.tasks.schemas import (
    AssigneesUpdate,
    TaskCreate,
    TaskHistoryCanViewOut,
    TaskHistoryEntryOut,
    TaskHistoryGrantCreate,
    TaskHistoryGrantOut,
    TaskListFilter,  # noqa: F401  — kept exported for downstream importers
    TaskOut,
    TaskStatusUpdate,
    TaskUpdate,
    WorkloadCheckOut,
    WorkloadWarning,
)
from app.domains.users.models import User
from app.shared.core.config import settings
from app.shared.core.rbac import Permission, Role, has_permission
from app.shared.db.session import get_db
from app.shared.kafka.producer import publish_notification


TASK_ASSIGNED_EVENT = "task.assigned"


async def _notify_task_assigned(
    db: AsyncSession,
    task: Task,
    assignee_ids: list[UUID],
    sender: User,
) -> None:
    """In-app row + kafka dispatch + FCM push for every newly assigned user.

    Same triple pattern used by deadline_requests so admin monitoring,
    realtime dashboards, and mobile devices all stay in sync.
    """
    if not assignee_ids:
        return
    title = f"Yangi topshiriq: {task.title}"
    body = (task.description or "Sizga yangi topshiriq berildi.")[:240]
    data = {"task_id": str(task.id), "priority": task.priority.value}
    for uid in assignee_ids:
        # Assign id eagerly so the same UUID can be forwarded to FCM data
        # and used by the Android client to dedupe push-vs-fetch row writes.
        notif_id = uuid.uuid4()
        db.add(
            Notification(
                id=notif_id,
                user_id=uid,
                type=NotificationType.TASK_ASSIGNED,
                title=title,
                body=body,
                data=data,
                channel=NotificationChannel.IN_APP,
            )
        )
        await publish_notification(
            user_id=str(uid),
            notif_type=NotificationType.TASK_ASSIGNED.value,
            title=title,
            body=body,
            data=data,
            channels=["push", "in_app"],
        )
        enqueue_push(
            user_id=uid,
            event_type=TASK_ASSIGNED_EVENT,
            title=title,
            body=body,
            data={**data, "id": str(notif_id)},
            source=NotificationSendSource.SYSTEM,
            sender_id=sender.id,
        )


async def _attach_assignment_delivery(
    db: AsyncSession, task: Task, out: TaskOut
) -> TaskOut:
    """Decorate AssigneeOut entries with latest task.assigned send-log row.

    Resolution: per assignee, find the newest NotificationSendLog with
    event_type='task.assigned' and triggered_at >= TaskAssignee.assigned_at.
    Returns 'pending' shape when no row exists yet (Celery hasn't run).
    """
    if not task.assignees:
        return out
    user_ids = [a.user_id for a in task.assignees]
    assigned_at = {a.user_id: a.assigned_at for a in task.assignees}
    rows = await db.execute(
        select(NotificationSendLog)
        .where(
            NotificationSendLog.event_type == TASK_ASSIGNED_EVENT,
            NotificationSendLog.recipient_user_id.in_(user_ids),
        )
        .order_by(NotificationSendLog.triggered_at.desc())
    )
    latest: dict[UUID, NotificationSendLog] = {}
    for log in rows.scalars().all():
        uid = log.recipient_user_id
        if uid is None or uid in latest:
            continue
        if log.triggered_at < assigned_at[uid]:
            continue
        latest[uid] = log

    updated = []
    for a in out.assignees:
        log = latest.get(a.user_id)
        if log is None:
            updated.append(a.model_copy(update={"notification_outcome": "pending"}))
        else:
            updated.append(
                a.model_copy(
                    update={
                        "notification_outcome": log.outcome.value,
                        "notification_at": log.triggered_at,
                        "notification_skip_reason": log.skip_reason,
                    }
                )
            )
    return out.model_copy(update={"assignees": updated})

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _load_task_query():
    return select(Task).options(
        selectinload(Task.assignees).selectinload(TaskAssignee.user),
        selectinload(Task.blockers),
    )


_ACTIVE_WORKLOAD_STATUSES = (
    TaskStatus.ASSIGNED,
    TaskStatus.IN_PROGRESS,
    TaskStatus.BLOCKER,
    TaskStatus.REVIEW,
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


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    body: TaskCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not has_permission(current_user.role, Permission.TASK_CREATE):
        raise HTTPException(status_code=403, detail="Permission denied")

    # TZ §5: soft workload warning — flag assignees already at/above active task threshold
    warnings = await _workload_warnings(db, body.assignee_ids)

    # Compute deadline
    deadline = body.deadline
    if not deadline:
        if body.type.value == "urgent":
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

    task = Task(
        title=body.title,
        description=body.description,
        type=body.type,
        priority=body.priority,
        creator_id=current_user.id,
        department_id=body.department_id,
        deadline=deadline,
        tags=body.tags,
        repeat_config=body.repeat_config,
        status=TaskStatus.CREATED,
    )
    db.add(task)
    await db.flush()

    for uid in body.assignee_ids:
        is_responsible = (uid == body.responsible_assignee_id) or (len(body.assignee_ids) == 1)
        db.add(TaskAssignee(task_id=task.id, user_id=uid, is_responsible=is_responsible, status=TaskStatus.ASSIGNED))

    for dep_id in body.depends_on_ids:
        db.add(TaskDependency(task_id=task.id, depends_on_id=dep_id))

    task.status = TaskStatus.ASSIGNED

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="created",
        new_data={"title": task.title, "assignees": [str(i) for i in body.assignee_ids]},
        user_id=current_user.id, user_email=current_user.email,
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
    if warnings:
        out = out.model_copy(update={"workload_warnings": warnings})
    return out


@router.get("", response_model=dict)
async def list_tasks(
    status_filter: TaskStatus | None = Query(None, alias="status"),
    priority_filter: str | None = Query(None, alias="priority"),
    type_filter: TaskType | None = Query(None, alias="type"),
    department_id: UUID | None = None,
    assignee_id: UUID | None = None,
    search: str | None = None,
    deadline_from: datetime | None = Query(None),
    deadline_to: datetime | None = Query(None),
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = _load_task_query()
    filters = []

    # Non-admin users see tasks assigned to them OR tasks they created
    # (creator monitors progress/status). Dept heads additionally see dept tasks.
    if current_user.role in (Role.XODIM, Role.BOLIM_BOSHLIGHI):
        assigned_to_me = Task.id.in_(
            select(TaskAssignee.task_id).where(TaskAssignee.user_id == current_user.id)
        )
        created_by_me = Task.creator_id == current_user.id
        if current_user.role == Role.BOLIM_BOSHLIGHI:
            filters.append(
                or_(
                    Task.department_id == current_user.department_id,
                    assigned_to_me,
                    created_by_me,
                )
            )
        else:
            filters.append(or_(assigned_to_me, created_by_me))

    if status_filter:
        filters.append(Task.status == status_filter)
    if type_filter:
        filters.append(Task.type == type_filter)
    if department_id:
        filters.append(Task.department_id == department_id)
    if assignee_id:
        filters.append(Task.id.in_(select(TaskAssignee.task_id).where(TaskAssignee.user_id == assignee_id)))
    if search:
        filters.append(or_(Task.title.ilike(f"%{search}%"), Task.description.ilike(f"%{search}%")))
    if deadline_from:
        filters.append(Task.deadline >= deadline_from)
    if deadline_to:
        filters.append(Task.deadline <= deadline_to)

    count_result = await db.execute(select(func.count()).select_from(Task).where(*filters))
    total = count_result.scalar()

    result = await db.execute(
        q.where(*filters).order_by(Task.deadline.asc().nullslast()).offset((page - 1) * page_size).limit(page_size)
    )
    tasks = result.scalars().all()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [TaskOut.model_validate(t) for t in tasks],
    }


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


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(
    task_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)
    out = TaskOut.model_validate(task)
    return await _attach_assignment_delivery(db, task, out)


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: UUID,
    body: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if not task:
        raise HTTPException(status_code=404)

    if not has_permission(current_user.role, Permission.TASK_UPDATE):
        raise HTTPException(status_code=403)

    updates = body.model_dump(exclude_none=True)

    # TZ §5: deadline change after task is overdue requires reason
    if "deadline" in updates and task.status == TaskStatus.OVERDUE and not updates.get("overdue_reason"):
        raise HTTPException(status_code=400, detail="overdue_reason required when changing deadline on overdue task")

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
    await db.refresh(task)
    return TaskOut.model_validate(task)


@router.patch("/{task_id}/assignees", response_model=TaskOut)
async def update_assignees(
    task_id: UUID,
    body: AssigneesUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Replace assignee list for a task. TZ §5: soft workload warning on 200."""
    if not has_permission(current_user.role, Permission.TASK_UPDATE):
        raise HTTPException(status_code=403, detail="Permission denied")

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

    allowed = STATUS_TRANSITIONS.get(task.status, [])
    if body.status not in allowed:
        raise HTTPException(status_code=400, detail=f"Transition {task.status} → {body.status} not allowed")

    # TZ §5: transitions TO or FROM overdue require reason
    if body.status == TaskStatus.OVERDUE and not body.overdue_reason:
        raise HTTPException(status_code=400, detail="overdue_reason required")
    if task.status == TaskStatus.OVERDUE and not body.overdue_reason:
        raise HTTPException(status_code=400, detail="overdue_reason required when leaving overdue state")

    old_status = task.status
    task.status = body.status

    if body.status == TaskStatus.DONE:
        task.completed_at = datetime.now(timezone.utc)

    if body.overdue_reason:
        task.overdue_reason = body.overdue_reason
    if body.proposed_deadline:
        task.proposed_deadline = body.proposed_deadline

    db.add(AuditLog(
        entity_type="task", entity_id=str(task.id),
        action="status_changed",
        old_data={"status": old_status.value},
        new_data={"status": body.status.value, "comment": body.comment},
        user_id=current_user.id, user_email=current_user.email,
    ))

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
    return TaskOut.model_validate(task)


# ---------------------------------------------------------------------------
# Task history — read + admin grant management
# ---------------------------------------------------------------------------


async def _task_exists(db: AsyncSession, task_id: UUID) -> bool:
    r = await db.execute(select(Task.id).where(Task.id == task_id))
    return r.scalar_one_or_none() is not None


async def _can_view_task_history(db: AsyncSession, user: User, task_id: UUID) -> bool:
    if user.role == Role.SUPER_ADMIN:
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
