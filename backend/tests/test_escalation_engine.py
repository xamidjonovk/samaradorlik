"""Escalation engine — TASK_FLOW.md §10 (projects-aa4).

Covers:
- celery scanner adds ESCALATED flag once threshold elapsed
- already-ESCALATED tasks are not re-flagged
- terminal / paused / locked tasks are skipped
- repeat-offender threshold flips assignment_locked
- assignment APIs reject locked users with 409
- admin unlock endpoint clears state + writes AuditLog
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.celery.tasks import escalation_check
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.tasks import api as tasks_api
from app.domains.tasks import escalation as esc_svc
from app.domains.tasks import flags as flag_svc
from app.domains.tasks.models import (
    Task,
    TaskApproval,
    TaskAssignee,
    TaskDependency,
    TaskFlag,
    TaskFlagType,
    TaskStatus,
)
from app.domains.users.models import User
from app.main import app
from app.shared.core.config import settings
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _silence_kafka(monkeypatch):
    """Escalation scanner publishes notifications — stub Kafka so tests
    don't need a broker. Same pattern as test_deadline_delayed_flag."""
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
    e1_id = uuid.uuid4()
    head_id = uuid.uuid4()
    rahbar_id = uuid.uuid4()
    dept_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        # Department row needed because tasks reference dept FK and the
        # scanner resolves the dept head via a User join.
        from app.domains.departments.models import Department

        db.add(
            Department(
                id=dept_id,
                name=f"esc_dept_{dept_id.hex[:6]}",
            )
        )
        db.add_all(
            [
                User(
                    id=creator_id,
                    username=f"esc_c_{creator_id.hex[:6]}",
                    email=f"esc_c_{creator_id.hex[:6]}@t.test",
                    full_name="EscCreator",
                    hashed_password="x",
                    role=Role.RAHBAR,
                    department_id=dept_id,
                    score=0,
                    is_active=True,
                ),
                User(
                    id=e1_id,
                    username=f"esc_e_{e1_id.hex[:6]}",
                    email=f"esc_e_{e1_id.hex[:6]}@t.test",
                    full_name="EscExec",
                    hashed_password="x",
                    role=Role.XODIM,
                    department_id=dept_id,
                    score=0,
                    is_active=True,
                ),
                User(
                    id=head_id,
                    username=f"esc_h_{head_id.hex[:6]}",
                    email=f"esc_h_{head_id.hex[:6]}@t.test",
                    full_name="EscHead",
                    hashed_password="x",
                    role=Role.BOLIM_BOSHLIGHI,
                    department_id=dept_id,
                    score=0,
                    is_active=True,
                ),
                User(
                    id=rahbar_id,
                    username=f"esc_r_{rahbar_id.hex[:6]}",
                    email=f"esc_r_{rahbar_id.hex[:6]}@t.test",
                    full_name="EscRahbar",
                    hashed_password="x",
                    role=Role.SUPER_ADMIN,
                    department_id=dept_id,
                    score=0,
                    is_active=True,
                ),
            ]
        )
        await db.commit()

    yield {
        "creator": creator_id,
        "e1": e1_id,
        "head": head_id,
        "rahbar": rahbar_id,
        "dept": dept_id,
    }

    async with AsyncSessionLocal() as db:
        from app.domains.departments.models import Department
        from app.domains.notifications.models import Notification

        all_uids = [creator_id, e1_id, head_id, rahbar_id]
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(all_uids)))
        await db.execute(delete(Notification).where(Notification.user_id.in_(all_uids)))
        rows = await db.execute(select(Task.id).where(Task.creator_id == creator_id))
        for (tid,) in rows.all():
            await db.execute(delete(TaskFlag).where(TaskFlag.task_id == tid))
            await db.execute(delete(TaskApproval).where(TaskApproval.task_id == tid))
            await db.execute(delete(TaskDependency).where(TaskDependency.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(all_uids)))
        await db.execute(delete(Department).where(Department.id == dept_id))
        await db.commit()


async def _make_overdue_task(
    actors,
    *,
    hours_past: int,
    status: TaskStatus = TaskStatus.IN_PROGRESS,
    paused: bool = False,
    assignee_id: uuid.UUID | None = None,
) -> uuid.UUID:
    past = datetime.now(timezone.utc) - timedelta(hours=hours_past)
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            Task(
                id=task_id,
                title="esc-task",
                creator_id=actors["creator"],
                department_id=actors["dept"],
                deadline=past,
                deadline_paused_at=past if paused else None,
                status=status,
            )
        )
        await db.flush()
        db.add(
            TaskAssignee(
                task_id=task_id,
                user_id=assignee_id or actors["e1"],
                status=TaskStatus.IN_PROGRESS,
            )
        )
        await db.commit()
    return task_id


# ---------- scanner ---------------------------------------------------------


async def test_scanner_sets_escalated_after_threshold(actors):
    threshold = settings.ESCALATION_THRESHOLD_HOURS
    task_id = await _make_overdue_task(actors, hours_past=threshold + 2)
    await escalation_check._do_check_escalations()
    async with AsyncSessionLocal() as db:
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.ESCALATED) is True


async def test_scanner_skips_below_threshold(actors):
    """Just-overdue tasks are DELAYED but not yet ESCALATED."""
    threshold = settings.ESCALATION_THRESHOLD_HOURS
    task_id = await _make_overdue_task(actors, hours_past=max(threshold - 1, 1))
    await escalation_check._do_check_escalations()
    async with AsyncSessionLocal() as db:
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.ESCALATED) is False


async def test_scanner_skips_terminal(actors):
    threshold = settings.ESCALATION_THRESHOLD_HOURS
    task_id = await _make_overdue_task(
        actors, hours_past=threshold + 5, status=TaskStatus.COMPLETED
    )
    await escalation_check._do_check_escalations()
    async with AsyncSessionLocal() as db:
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.ESCALATED) is False


async def test_scanner_skips_paused(actors):
    threshold = settings.ESCALATION_THRESHOLD_HOURS
    task_id = await _make_overdue_task(actors, hours_past=threshold + 5, paused=True)
    await escalation_check._do_check_escalations()
    async with AsyncSessionLocal() as db:
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.ESCALATED) is False


async def test_scanner_idempotent(actors):
    threshold = settings.ESCALATION_THRESHOLD_HOURS
    task_id = await _make_overdue_task(actors, hours_past=threshold + 2)
    await escalation_check._do_check_escalations()
    await escalation_check._do_check_escalations()
    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(TaskFlag).where(
                TaskFlag.task_id == task_id,
                TaskFlag.flag_type == TaskFlagType.ESCALATED,
            )
        )
        assert len(rows.scalars().all()) == 1


# ---------- repeat-offender lock -------------------------------------------


async def test_repeat_offender_locks_user(actors):
    """Crossing ESCALATION_REPEAT_LIMIT active escalations flips the lock."""
    threshold = settings.ESCALATION_THRESHOLD_HOURS
    for _ in range(settings.ESCALATION_REPEAT_LIMIT):
        await _make_overdue_task(actors, hours_past=threshold + 3)
    await escalation_check._do_check_escalations()
    async with AsyncSessionLocal() as db:
        u = await db.get(User, actors["e1"])
        assert u.assignment_locked is True
        assert u.locked_at is not None
        assert "Auto-locked" in (u.locked_reason or "")


async def test_below_limit_does_not_lock(actors):
    threshold = settings.ESCALATION_THRESHOLD_HOURS
    limit = settings.ESCALATION_REPEAT_LIMIT
    for _ in range(max(limit - 1, 0)):
        await _make_overdue_task(actors, hours_past=threshold + 3)
    await escalation_check._do_check_escalations()
    async with AsyncSessionLocal() as db:
        u = await db.get(User, actors["e1"])
        assert u.assignment_locked is False


# ---------- assignment guard -----------------------------------------------


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.fixture
def stub_assign_notify(monkeypatch):
    monkeypatch.setattr(
        "app.domains.notifications.consumer.enqueue_push",
        lambda **kw: None,
    )
    monkeypatch.setattr(
        "app.domains.notifications.consumer.kafka_publish_notification",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(tasks_api, "publish_task_created", AsyncMock(return_value=None))
    monkeypatch.setattr(
        tasks_api, "publish_task_status_changed", AsyncMock(return_value=None)
    )


async def test_create_task_rejects_locked_assignee(actors, stub_assign_notify):
    async with AsyncSessionLocal() as db:
        u = await db.get(User, actors["e1"])
        u.assignment_locked = True
        u.locked_at = datetime.now(timezone.utc)
        u.locked_reason = "test"
        await db.commit()

    creator = await _get_user(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            "/v1/tasks",
            json={
                "title": "T",
                "type": "simple",
                "priority": "medium",
                "department_id": str(actors["dept"]),
                "assignee_ids": [str(actors["e1"])],
                "responsible_assignee_id": str(actors["e1"]),
                "depends_on_ids": [],
                "tags": [],
            },
        )
        assert r.status_code == 409
        assert "locked" in r.json()["detail"].lower()
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


# ---------- admin unlock endpoint ------------------------------------------


async def test_admin_unlock_clears_state_and_audits(actors):
    async with AsyncSessionLocal() as db:
        u = await db.get(User, actors["e1"])
        u.assignment_locked = True
        u.locked_at = datetime.now(timezone.utc)
        u.locked_reason = "auto"
        await db.commit()

    rahbar = await _get_user(actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r = await client.post(f"/v1/admin/users/{actors['e1']}/unlock-assignments")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["assignment_locked"] is False
        assert body["locked_at"] is None
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(AuditLog).where(
                AuditLog.entity_type == "user",
                AuditLog.entity_id == str(actors["e1"]),
                AuditLog.action == "assignment_unlocked",
            )
        )
        logs = rows.scalars().all()
        assert len(logs) == 1


async def test_admin_unlock_404_for_unknown(actors):
    rahbar = await _get_user(actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r = await client.post(f"/v1/admin/users/{uuid.uuid4()}/unlock-assignments")
        assert r.status_code == 404
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_admin_unlock_409_when_not_locked(actors):
    rahbar = await _get_user(actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r = await client.post(f"/v1/admin/users/{actors['e1']}/unlock-assignments")
        assert r.status_code == 409
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


# ---------- service helpers (no celery) -------------------------------------


async def test_count_active_escalations_distinct(actors):
    """A task with N assignees still counts as one strike per task."""
    threshold = settings.ESCALATION_THRESHOLD_HOURS
    t1 = await _make_overdue_task(actors, hours_past=threshold + 2)
    t2 = await _make_overdue_task(actors, hours_past=threshold + 3)
    async with AsyncSessionLocal() as db:
        await flag_svc.set_flag(db, task_id=t1, flag_type=TaskFlagType.ESCALATED)
        await flag_svc.set_flag(db, task_id=t2, flag_type=TaskFlagType.ESCALATED)
        await db.commit()
        n = await esc_svc.count_active_escalations(db, actors["e1"])
        assert n == 2


async def _get_user(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)
