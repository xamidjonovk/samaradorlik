"""Effort-estimate slack watchdog — samaradorlik-hpj.3 (EW-3).

Covers:
- slack math: safe side stays quiet, at-risk side flags + notifies
- boundary: slack == buffer is at-risk (spec says `slack <= buffer`)
- dedup: a second pass does not re-flag or re-notify
- no deadline → skipped
- assignee already IN_PROGRESS → dropped
- terminal / paused tasks → skipped
- re-nag fires while reviewed_at is NULL, respects the interval, and stops
  once the wizard is completed
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.celery.tasks import estimate_watchdog
from app.domains.audit.models import AuditLog
from app.domains.notifications.models import Notification, NotificationType
from app.domains.tasks.models import (
    EffortRange,
    Task,
    TaskAssignee,
    TaskFlag,
    TaskFlagType,
    TaskStatus,
)
from app.domains.users.models import User
from app.shared.core.config import settings
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _silence_kafka(monkeypatch):
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.domains.notifications.service.enqueue_push",
        lambda **kw: None,
    )


@pytest.fixture
async def actors():
    creator_id = uuid.uuid4()
    exec_id = uuid.uuid4()
    dept_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        from app.domains.departments.models import Department

        db.add(Department(id=dept_id, name=f"ew_dept_{dept_id.hex[:6]}"))
        db.add_all([
            User(
                id=creator_id,
                username=f"ew_c_{creator_id.hex[:6]}",
                email=f"ew_c_{creator_id.hex[:6]}@t.test",
                full_name="EwCreator",
                hashed_password="x",
                role=Role.RAHBAR,
                department_id=dept_id,
                score=0,
                is_active=True,
            ),
            User(
                id=exec_id,
                username=f"ew_e_{exec_id.hex[:6]}",
                email=f"ew_e_{exec_id.hex[:6]}@t.test",
                full_name="EwExec",
                hashed_password="x",
                role=Role.XODIM,
                department_id=dept_id,
                score=0,
                is_active=True,
            ),
        ])
        await db.commit()

    yield {"creator": creator_id, "exec": exec_id, "dept": dept_id}

    async with AsyncSessionLocal() as db:
        from app.domains.departments.models import Department

        uids = [creator_id, exec_id]
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(uids)))
        await db.execute(
            delete(Notification).where(Notification.user_id.in_(uids))
        )
        rows = await db.execute(
            select(Task.id).where(Task.creator_id == creator_id)
        )
        for (tid,) in rows.all():
            await db.execute(delete(TaskFlag).where(TaskFlag.task_id == tid))
            await db.execute(
                delete(TaskAssignee).where(TaskAssignee.task_id == tid)
            )
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(uids)))
        await db.execute(delete(Department).where(Department.id == dept_id))
        await db.commit()


async def _make(
    actors,
    *,
    deadline_in_hours: float | None,
    estimate: EffortRange | None,
    assignee_status: TaskStatus = TaskStatus.ASSIGNED,
    task_status: TaskStatus = TaskStatus.ASSIGNED,
    reviewed: bool = True,
    paused: bool = False,
) -> uuid.UUID:
    now = datetime.now(timezone.utc)
    task_id = uuid.uuid4()
    deadline = (
        now + timedelta(hours=deadline_in_hours)
        if deadline_in_hours is not None
        else None
    )
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id,
            title="ew-task",
            creator_id=actors["creator"],
            department_id=actors["dept"],
            deadline=deadline,
            deadline_paused_at=now if paused else None,
            status=task_status,
        ))
        await db.flush()
        db.add(TaskAssignee(
            task_id=task_id,
            user_id=actors["exec"],
            is_responsible=True,
            status=assignee_status,
            effort_estimate=estimate,
            reviewed_at=now if reviewed else None,
        ))
        await db.commit()
    return task_id


async def _has_flag(task_id: uuid.UUID) -> bool:
    async with AsyncSessionLocal() as db:
        row = await db.execute(
            select(TaskFlag).where(
                TaskFlag.task_id == task_id,
                TaskFlag.flag_type == TaskFlagType.AT_RISK_UNSTARTED,
                TaskFlag.resolved_at.is_(None),
            )
        )
        return row.scalar_one_or_none() is not None


async def _notif_count(user_id: uuid.UUID, ntype: NotificationType) -> int:
    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(Notification).where(
                Notification.user_id == user_id, Notification.type == ntype
            )
        )
        return len(rows.scalars().all())


async def test_safe_slack_does_not_flag(actors):
    # 7d left, 3d estimate → 4d of slack. Comfortable.
    task_id = await _make(
        actors, deadline_in_hours=168, estimate=EffortRange.D2_3
    )
    await estimate_watchdog._do_check_estimate_slack()
    assert await _has_flag(task_id) is False
    assert await _notif_count(
        actors["exec"], NotificationType.TASK_AT_RISK_UNSTARTED
    ) == 0


async def test_at_risk_slack_flags_and_notifies(actors):
    # 12h left, 1-day estimate (ub 24h) → slack -12h.
    task_id = await _make(
        actors, deadline_in_hours=12, estimate=EffortRange.D1
    )
    await estimate_watchdog._do_check_estimate_slack()
    assert await _has_flag(task_id) is True
    assert await _notif_count(
        actors["exec"], NotificationType.TASK_AT_RISK_UNSTARTED
    ) == 1


async def test_boundary_slack_equals_buffer_is_at_risk(actors):
    # Exactly the estimate's worth of time left → slack == 0 == default
    # buffer, and the spec warns on `slack <= buffer`.
    assert settings.WATCHDOG_SLACK_BUFFER_HOURS == 0
    task_id = await _make(
        actors, deadline_in_hours=4, estimate=EffortRange.H1_4
    )
    await estimate_watchdog._do_check_estimate_slack()
    assert await _has_flag(task_id) is True


async def test_dedup_no_spam_on_second_pass(actors):
    task_id = await _make(
        actors, deadline_in_hours=12, estimate=EffortRange.D1
    )
    await estimate_watchdog._do_check_estimate_slack()
    await estimate_watchdog._do_check_estimate_slack()
    assert await _has_flag(task_id) is True
    # Flag already active on the second pass → exactly one notification.
    assert await _notif_count(
        actors["exec"], NotificationType.TASK_AT_RISK_UNSTARTED
    ) == 1


async def test_no_deadline_is_skipped(actors):
    task_id = await _make(
        actors, deadline_in_hours=None, estimate=EffortRange.GT_1W
    )
    await estimate_watchdog._do_check_estimate_slack()
    assert await _has_flag(task_id) is False


async def test_in_progress_assignee_is_dropped(actors):
    # Already started — the watchdog only nags people who have not begun.
    task_id = await _make(
        actors,
        deadline_in_hours=1,
        estimate=EffortRange.D4_7,
        assignee_status=TaskStatus.IN_PROGRESS,
        task_status=TaskStatus.IN_PROGRESS,
    )
    await estimate_watchdog._do_check_estimate_slack()
    assert await _has_flag(task_id) is False


async def test_terminal_task_is_skipped(actors):
    task_id = await _make(
        actors,
        deadline_in_hours=1,
        estimate=EffortRange.D4_7,
        task_status=TaskStatus.CANCELLED,
    )
    await estimate_watchdog._do_check_estimate_slack()
    assert await _has_flag(task_id) is False


async def test_paused_deadline_is_skipped(actors):
    task_id = await _make(
        actors,
        deadline_in_hours=1,
        estimate=EffortRange.D4_7,
        paused=True,
    )
    await estimate_watchdog._do_check_estimate_slack()
    assert await _has_flag(task_id) is False


async def test_no_estimate_takes_renag_path_not_watchdog(actors):
    # Unsized + un-reviewed: no flag (nothing to compute), but a re-nag.
    task_id = await _make(
        actors, deadline_in_hours=2, estimate=None, reviewed=False
    )
    await estimate_watchdog._do_check_estimate_slack()
    assert await _has_flag(task_id) is False
    assert await _notif_count(
        actors["exec"], NotificationType.TASK_REVIEW_REQUESTED
    ) == 1


async def test_renag_respects_interval_then_repeats(actors):
    await _make(actors, deadline_in_hours=200, estimate=None, reviewed=False)

    await estimate_watchdog._do_check_estimate_slack()
    assert await _notif_count(
        actors["exec"], NotificationType.TASK_REVIEW_REQUESTED
    ) == 1

    # Immediately again — inside the interval, so no second prompt.
    await estimate_watchdog._do_check_estimate_slack()
    assert await _notif_count(
        actors["exec"], NotificationType.TASK_REVIEW_REQUESTED
    ) == 1

    # Age the prompt past the interval → the next pass nags again.
    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(Notification).where(
                Notification.user_id == actors["exec"],
                Notification.type == NotificationType.TASK_REVIEW_REQUESTED,
            )
        )
        for n in rows.scalars().all():
            n.created_at = datetime.now(timezone.utc) - timedelta(
                hours=settings.WIZARD_RENAG_INTERVAL_HOURS + 1
            )
        await db.commit()

    await estimate_watchdog._do_check_estimate_slack()
    assert await _notif_count(
        actors["exec"], NotificationType.TASK_REVIEW_REQUESTED
    ) == 2


async def test_renag_stops_once_reviewed(actors):
    await _make(actors, deadline_in_hours=200, estimate=None, reviewed=True)
    await estimate_watchdog._do_check_estimate_slack()
    assert await _notif_count(
        actors["exec"], NotificationType.TASK_REVIEW_REQUESTED
    ) == 0
