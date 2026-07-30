"""TZ §4: hourly Celery beat job that materializes due TaskRecurrence rows."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from celery import shared_task
from croniter import croniter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

logger = logging.getLogger(__name__)


def _run_async(coro):
    """Run on the worker's persistent loop — see app.shared.celery.loop."""
    from app.shared.celery.loop import run_async

    return run_async(coro)


def _next_after(cron_expr: str, tz_name: str, after: datetime) -> datetime:
    tz = ZoneInfo(tz_name)
    base_local = after.astimezone(tz)
    return croniter(cron_expr, base_local).get_next(datetime).astimezone(timezone.utc)


async def materialize_one(db: AsyncSession, rec, *, advance_schedule: bool) -> "Task":
    """Clone the template Task into a new active Task and link parent_recurring_id.

    advance_schedule=True bumps next_run_at via cron (used by beat). False is for run-now.
    """
    from app.domains.tasks.models import Task, TaskAssignee, TaskDependency, TaskStatus
    from app.domains.taskflow import service as flow_service
    from app.domains.users.models import User
    from app.shared.kafka.producer import publish_task_created

    template_q = await db.execute(
        select(Task)
        .options(
            selectinload(Task.assignees),
            selectinload(Task.dependencies),
        )
        .where(Task.id == rec.template_task_id)
    )
    template = template_q.scalar_one_or_none()
    if template is None:
        logger.warning("Recurrence %s template missing — deactivating", rec.id)
        rec.active = False
        return None  # type: ignore

    now = datetime.now(timezone.utc)

    # Compute deadline for the materialized task.
    if rec.recurrence_type is not None and rec.time_of_day is not None:
        # Structured: this occurrence is due at the next time_of_day that is
        # still ahead. Generation fires when the previous occurrence's deadline
        # passes, so "next" is normally tomorrow (daily), next week (weekly)...
        # Same helper the create endpoint uses, so template and occurrences
        # always agree.
        from app.domains.recurrences.service import first_occurrence_deadline
        deadline = first_occurrence_deadline(rec, now)
    else:
        # Legacy: deadline = now + deadline_offset_hours.
        deadline = now + timedelta(hours=rec.deadline_offset_hours)

    new_task = Task(
        title=template.title,
        description=template.description,
        type=template.type,
        priority=template.priority,
        creator_id=rec.created_by,
        department_id=template.department_id,
        source_id=template.source_id,
        deadline=deadline,
        tags=list(template.tags or []),
        parent_recurring_id=rec.template_task_id,
        status=TaskStatus.ASSIGNED,
    )
    db.add(new_task)
    await db.flush()

    # task-flow gate: materialization clones the template's assignees, but the
    # creator's flow policy may have changed since the template was authored.
    # Re-validate against the creator's CURRENT rules — keep the allowed subset,
    # flag the rest for review instead of silently carrying a now-illegal assignee.
    creator = (
        await db.execute(select(User).where(User.id == rec.created_by))
    ).scalar_one_or_none()
    resp_map = {a.user_id: a.is_responsible for a in template.assignees}
    template_ids = [a.user_id for a in template.assignees]
    if creator is not None:
        allowed_ids, rejected_ids = await flow_service.split_assignees(
            db, creator, template_ids
        )
    else:
        # creator gone → treat all as rejected so the task is flagged, not silently assigned.
        allowed_ids, rejected_ids = [], template_ids

    for uid in allowed_ids:
        db.add(
            TaskAssignee(
                task_id=new_task.id,
                user_id=uid,
                is_responsible=resp_map.get(uid, False),
                status=TaskStatus.ASSIGNED,
            )
        )
    if not allowed_ids:
        # nobody assignable yet — leave in CREATED until a reviewer resolves.
        new_task.status = TaskStatus.CREATED
    if rejected_ids and creator is not None:
        await flow_service.flag_task_for_review(
            db, new_task, creator=creator,
            rejected_ids=rejected_ids, context="recurring",
        )
    for dep in template.dependencies:
        db.add(TaskDependency(task_id=new_task.id, depends_on_id=dep.depends_on_id))

    rec.last_run_at = now
    if advance_schedule:
        if rec.recurrence_type is not None:
            # Structured recurrence: the next generation happens when THIS
            # occurrence's deadline passes, so the schedule and the deadline are
            # the same instant. Month-end clamping is handled inside the helper
            # (day_of_month=31 in February means the 28th/29th).
            rec.next_run_at = deadline
        else:
            # Legacy raw-cron row: unchanged path.
            rec.next_run_at = _next_after(rec.cron_expr, rec.timezone, now)

    await db.flush()

    await publish_task_created(
        task_id=str(new_task.id),
        creator_id=str(rec.created_by),
        dept_id=str(new_task.department_id) if new_task.department_id else None,
        assignee_ids=[str(uid) for uid in allowed_ids],
    )
    logger.info("Materialized task %s from recurrence %s", new_task.id, rec.id)
    return new_task


@shared_task(name="app.celery.tasks.recurring.generate_recurring_tasks", bind=True, max_retries=3)
def generate_recurring_tasks(self):
    try:
        _run_async(_do_generate())
    except Exception as exc:
        logger.error("generate_recurring_tasks failed: %s", exc)
        raise self.retry(exc=exc, countdown=60)


async def _do_generate():
    from app.shared.db.session import AsyncSessionLocal
    from app.domains.recurrences.models import TaskRecurrence

    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(TaskRecurrence).where(
                TaskRecurrence.active.is_(True),
                TaskRecurrence.next_run_at <= now,
            )
        )
        due = result.scalars().all()
        for rec in due:
            await materialize_one(db, rec, advance_schedule=True)
        await db.commit()
        logger.info("Materialized %d recurring tasks", len(due))
