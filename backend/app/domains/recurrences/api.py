"""TZ §4: Takrorlanuvchi (recurring) tasks — CRUD for TaskRecurrence."""
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user, require_permission
from app.shared.core.rbac import Permission, Role
from app.domains.recurrences.models import TaskRecurrence
from app.domains.recurrences.schemas import (
    TaskRecurrenceCreate,
    TaskRecurrenceOut,
    TaskRecurrenceUpdate,
)
from app.domains.recurrences.service import (
    build_cron_expr,
    can_manage,
    compute_next,
    next_generation_at,
)
from app.domains.audit.models import AuditLog
from app.domains.tasks.models import Task
from app.domains.users.models import User
from app.shared.db.session import get_db

router = APIRouter(prefix="/recurrences", tags=["recurrences"])


@router.get("", response_model=List[TaskRecurrenceOut])
async def list_recurrences(
    active: Optional[bool] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = select(TaskRecurrence)
    if current_user.role not in (Role.SUPER_ADMIN, Role.RAHBAR):
        q = q.where(TaskRecurrence.created_by == current_user.id)
    if active is not None:
        q = q.where(TaskRecurrence.active.is_(active))
    q = q.order_by(TaskRecurrence.created_at.desc())
    result = await db.execute(q)
    return [TaskRecurrenceOut.model_validate(r) for r in result.scalars().all()]


@router.get("/{rec_id}", response_model=TaskRecurrenceOut)
async def get_recurrence(
    rec_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(TaskRecurrence).where(TaskRecurrence.id == rec_id))
    rec = result.scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail="Recurrence not found")
    if not can_manage(current_user, rec):
        raise HTTPException(status_code=403, detail="Permission denied")
    return TaskRecurrenceOut.model_validate(rec)


@router.post("", response_model=TaskRecurrenceOut, status_code=status.HTTP_201_CREATED)
async def create_recurrence(
    body: TaskRecurrenceCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission(Permission.TASK_CREATE)),
):

    template = (
        await db.execute(select(Task).where(Task.id == body.template_task_id))
    ).scalar_one_or_none()
    if template is None:
        raise HTTPException(status_code=404, detail="Template task not found")

    try:
        if body.recurrence_type is not None:
            # Structured path: derive cron_expr and compute next_run via calendar math.
            cron_expr = build_cron_expr(
                body.recurrence_type,
                body.time_of_day,
                body.day_of_week,
                body.day_of_month,
                body.quarter_start_month,
            )
            # Build a temporary rec-like object so the schedule helper can read fields.
            _tmp = TaskRecurrence(
                timezone=body.timezone,
                recurrence_type=body.recurrence_type,
                time_of_day=body.time_of_day,
                day_of_week=body.day_of_week,
                day_of_month=body.day_of_month,
                quarter_start_month=body.quarter_start_month,
            )
            # Generate the next occurrence as soon as the current one is due.
            next_run = next_generation_at(_tmp)
        else:
            # Legacy path: caller-supplied cron_expr.
            cron_expr = body.cron_expr
            next_run = compute_next(cron_expr, body.timezone)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid recurrence config: {exc}")

    rec = TaskRecurrence(
        name=body.name,
        description=body.description,
        cron_expr=cron_expr,
        timezone=body.timezone,
        template_task_id=body.template_task_id,
        created_by=current_user.id,
        deadline_offset_hours=body.deadline_offset_hours,
        active=body.active,
        next_run_at=next_run,
        recurrence_type=body.recurrence_type,
        time_of_day=body.time_of_day,
        day_of_week=body.day_of_week,
        day_of_month=body.day_of_month,
        quarter_start_month=body.quarter_start_month,
    )
    db.add(rec)
    db.add(
        AuditLog(
            entity_type="task_recurrence",
            entity_id=str(rec.id),
            action="created",
            new_data={
                "name": rec.name,
                "cron_expr": rec.cron_expr,
                "template_task_id": str(rec.template_task_id),
            },
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )
    await db.commit()
    await db.refresh(rec)
    return TaskRecurrenceOut.model_validate(rec)


@router.patch("/{rec_id}", response_model=TaskRecurrenceOut)
async def update_recurrence(
    rec_id: UUID,
    body: TaskRecurrenceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(TaskRecurrence).where(TaskRecurrence.id == rec_id))
    rec = result.scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail="Recurrence not found")
    if not can_manage(current_user, rec):
        raise HTTPException(status_code=403, detail="Permission denied")

    updates = body.model_dump(exclude_unset=True)
    old_data = {
        "name": rec.name,
        "cron_expr": rec.cron_expr,
        "active": rec.active,
        "deadline_offset_hours": rec.deadline_offset_hours,
    }

    for field, value in updates.items():
        setattr(rec, field, value)

    if "cron_expr" in updates or "timezone" in updates or updates.get("active") is True:
        try:
            if rec.recurrence_type is not None:
                # Structured row: the schedule comes from time_of_day, not from
                # the stored cron_expr (which is midnight-based and kept only
                # for legacy display). Recomputing from cron here would move
                # generation back to midnight and lose the chosen clock time.
                rec.next_run_at = next_generation_at(rec)
            else:
                rec.next_run_at = compute_next(rec.cron_expr, rec.timezone)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid cron/timezone: {exc}")

    db.add(
        AuditLog(
            entity_type="task_recurrence",
            entity_id=str(rec.id),
            action="updated",
            old_data=old_data,
            new_data=updates,
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )
    await db.commit()
    await db.refresh(rec)
    return TaskRecurrenceOut.model_validate(rec)


@router.delete("/{rec_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_recurrence(
    rec_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(TaskRecurrence).where(TaskRecurrence.id == rec_id))
    rec = result.scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail="Recurrence not found")
    if not can_manage(current_user, rec):
        raise HTTPException(status_code=403, detail="Permission denied")
    db.add(
        AuditLog(
            entity_type="task_recurrence",
            entity_id=str(rec.id),
            action="deleted",
            old_data={"name": rec.name, "cron_expr": rec.cron_expr},
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )
    await db.delete(rec)
    await db.commit()


@router.post("/{rec_id}/run-now", response_model=TaskRecurrenceOut)
async def run_recurrence_now(
    rec_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Manually materialize a Task from this recurrence template."""
    from app.celery.tasks.recurring import materialize_one

    result = await db.execute(select(TaskRecurrence).where(TaskRecurrence.id == rec_id))
    rec = result.scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail="Recurrence not found")
    if not can_manage(current_user, rec):
        raise HTTPException(status_code=403, detail="Permission denied")

    await materialize_one(db, rec, advance_schedule=False)
    await db.commit()
    await db.refresh(rec)
    return TaskRecurrenceOut.model_validate(rec)
