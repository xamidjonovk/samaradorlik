from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, func
from sqlalchemy.orm import selectinload
from datetime import datetime, timezone

from app.db.session import get_db
from app.models.user import User
from app.models.task import Task, TaskAssignee, TaskStatus, TaskType, TaskDependency
from app.schemas.task import TaskCreate, TaskUpdate, TaskStatusUpdate, TaskOut, TaskListFilter
from app.core.rbac import Role, Permission, has_permission
from app.api.v1.auth import get_current_user
from app.kafka.producer import publish_task_created, publish_task_status_changed
from app.models.audit import AuditLog
from app.core.config import settings

router = APIRouter(prefix="/tasks", tags=["tasks"])


def _load_task_query():
    return select(Task).options(
        selectinload(Task.assignees).selectinload(TaskAssignee.user),
        selectinload(Task.blockers),
    )


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
async def create_task(
    body: TaskCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not has_permission(current_user.role, Permission.TASK_CREATE):
        raise HTTPException(status_code=403, detail="Permission denied")

    # Workload warning — check if any assignee has too many in-progress tasks
    warnings = []
    for uid in body.assignee_ids:
        count_result = await db.execute(
            select(func.count()).select_from(TaskAssignee).join(Task).where(
                and_(
                    TaskAssignee.user_id == uid,
                    Task.status == TaskStatus.IN_PROGRESS,
                )
            )
        )
        count = count_result.scalar()
        if count >= settings.WORKLOAD_WARNING_THRESHOLD:
            warnings.append(str(uid))

    # Compute deadline
    deadline = body.deadline
    if not deadline:
        if body.type.value == "urgent":
            from datetime import timedelta
            deadline = datetime.now(timezone.utc) + timedelta(hours=settings.URGENT_TASK_DEADLINE_HOURS)
        else:
            from app.services.business_calendar import business_deadline_default
            deadline = await business_deadline_default(
                db, datetime.now(timezone.utc), settings.DEFAULT_DEADLINE_DAYS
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

    # Assignees
    for uid in body.assignee_ids:
        is_responsible = (uid == body.responsible_assignee_id) or (len(body.assignee_ids) == 1)
        db.add(TaskAssignee(task_id=task.id, user_id=uid, is_responsible=is_responsible, status=TaskStatus.ASSIGNED))

    # Dependencies
    for dep_id in body.depends_on_ids:
        db.add(TaskDependency(task_id=task.id, depends_on_id=dep_id))

    task.status = TaskStatus.ASSIGNED

    # Audit log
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

    # Kafka
    await publish_task_created(
        task_id=str(task.id),
        creator_id=str(current_user.id),
        dept_id=str(body.department_id) if body.department_id else None,
        assignee_ids=[str(i) for i in body.assignee_ids],
    )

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
    page: int = 1,
    page_size: int = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = _load_task_query()
    filters = []

    # Non-admin users see only their tasks or dept tasks
    if current_user.role == Role.XODIM:
        filters.append(
            Task.id.in_(select(TaskAssignee.task_id).where(TaskAssignee.user_id == current_user.id))
        )
    elif current_user.role == Role.BOLIM_BOSHLIGHI:
        filters.append(Task.department_id == current_user.department_id)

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
    return TaskOut.model_validate(task)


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


@router.post("/{task_id}/status", response_model=TaskOut)
async def update_status(
    task_id: UUID,
    body: TaskStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.models.task import STATUS_TRANSITIONS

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

    # Re-fetch with eager loads for TaskOut
    result = await db.execute(_load_task_query().where(Task.id == task_id))
    task = result.scalar_one()
    return TaskOut.model_validate(task)
