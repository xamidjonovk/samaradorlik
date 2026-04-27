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
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def _next_after(cron_expr: str, tz_name: str, after: datetime) -> datetime:
    tz = ZoneInfo(tz_name)
    base_local = after.astimezone(tz)
    return croniter(cron_expr, base_local).get_next(datetime).astimezone(timezone.utc)


async def materialize_one(db: AsyncSession, rec, *, advance_schedule: bool) -> "Task":
    """Clone the template Task into a new active Task and link parent_recurring_id.

    advance_schedule=True bumps next_run_at via cron (used by beat). False is for run-now.
    """
    from app.domains.tasks.models import Task, TaskAssignee, TaskDependency, TaskStatus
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
    new_task = Task(
        title=template.title,
        description=template.description,
        type=template.type,
        priority=template.priority,
        creator_id=rec.created_by,
        department_id=template.department_id,
        deadline=now + timedelta(hours=rec.deadline_offset_hours),
        tags=list(template.tags or []),
        parent_recurring_id=rec.template_task_id,
        status=TaskStatus.ASSIGNED,
    )
    db.add(new_task)
    await db.flush()

    for a in template.assignees:
        db.add(
            TaskAssignee(
                task_id=new_task.id,
                user_id=a.user_id,
                is_responsible=a.is_responsible,
                status=TaskStatus.ASSIGNED,
            )
        )
    for dep in template.dependencies:
        db.add(TaskDependency(task_id=new_task.id, depends_on_id=dep.depends_on_id))

    rec.last_run_at = now
    if advance_schedule:
        rec.next_run_at = _next_after(rec.cron_expr, rec.timezone, now)

    await db.flush()

    await publish_task_created(
        task_id=str(new_task.id),
        creator_id=str(rec.created_by),
        dept_id=str(new_task.department_id) if new_task.department_id else None,
        assignee_ids=[str(a.user_id) for a in template.assignees],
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
