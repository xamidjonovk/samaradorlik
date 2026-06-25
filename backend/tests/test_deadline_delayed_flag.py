"""Deadline expiry → DELAYED flag, no status flip (projects-sa5 / TASK_FLOW.md §7)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.celery.tasks import deadline_check
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.deadline_requests.models import (
    DeadlineChangeRequest,
    DeadlineRequestStatus,
)
from app.domains.tasks import api as tasks_api
from app.domains.tasks import flags as flag_svc
from app.domains.tasks.models import (
    Task,
    TaskApproval,
    TaskAssignee,
    TaskFlag,
    TaskFlagType,
    TaskStatus,
)
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def actors():
    creator_id = uuid.uuid4()
    e1_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"dc_{creator_id.hex[:6]}", id=creator_id, email=f"dc_{creator_id.hex[:6]}@t.test",
                 full_name="DCreator", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
            User(username=f"de_{e1_id.hex[:6]}", id=e1_id, email=f"de_{e1_id.hex[:6]}@t.test",
                 full_name="DExec", hashed_password="x", role=Role.XODIM, score=0, is_active=True),
        ])
        await db.commit()
    yield {"creator": creator_id, "e1": e1_id}
    async with AsyncSessionLocal() as db:
        all_uids = [creator_id, e1_id]
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(all_uids)))
        rows = await db.execute(select(Task.id).where(Task.creator_id == creator_id))
        for (tid,) in rows.all():
            await db.execute(delete(DeadlineChangeRequest).where(DeadlineChangeRequest.task_id == tid))
            await db.execute(delete(TaskFlag).where(TaskFlag.task_id == tid))
            await db.execute(delete(TaskApproval).where(TaskApproval.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(all_uids)))
        await db.commit()


@pytest.fixture
def stubs(monkeypatch):
    monkeypatch.setattr(
        "app.domains.notifications.consumer.enqueue_push",
        lambda **kw: None,
    )
    monkeypatch.setattr(
        "app.domains.notifications.consumer.kafka_publish_notification",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(tasks_api, "publish_task_status_changed", AsyncMock(return_value=None))


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _get(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def _make_overdue_task(actors, *, status: TaskStatus, paused: bool = False) -> uuid.UUID:
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="overdue",
            creator_id=actors["creator"],
            deadline=past,
            deadline_paused_at=past if paused else None,
            status=status,
        ))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id, user_id=actors["e1"], status=TaskStatus.IN_PROGRESS))
        await db.commit()
    return task_id


async def test_scanner_sets_delayed_flag_no_status_flip(actors, monkeypatch):
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.domains.notifications.service.enqueue_push",
        lambda **kw: None,
    )
    task_id = await _make_overdue_task(actors, status=TaskStatus.IN_PROGRESS)
    await deadline_check._do_check_overdue()
    async with AsyncSessionLocal() as db:
        t = await db.get(Task, task_id)
        assert t.status == TaskStatus.IN_PROGRESS  # NOT flipped
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.DELAYED) is True


async def test_scanner_skips_paused(actors, monkeypatch):
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.domains.notifications.service.enqueue_push",
        lambda **kw: None,
    )
    task_id = await _make_overdue_task(actors, status=TaskStatus.IN_PROGRESS, paused=True)
    await deadline_check._do_check_overdue()
    async with AsyncSessionLocal() as db:
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.DELAYED) is False


async def test_scanner_skips_terminal(actors, monkeypatch):
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.domains.notifications.service.enqueue_push",
        lambda **kw: None,
    )
    task_id = await _make_overdue_task(actors, status=TaskStatus.COMPLETED)
    await deadline_check._do_check_overdue()
    async with AsyncSessionLocal() as db:
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.DELAYED) is False


async def test_scanner_keeps_review_status(actors, monkeypatch):
    """IN_REVIEW + expired stays IN_REVIEW + DELAYED (spec §7)."""
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.domains.notifications.service.enqueue_push",
        lambda **kw: None,
    )
    task_id = await _make_overdue_task(actors, status=TaskStatus.IN_REVIEW)
    await deadline_check._do_check_overdue()
    async with AsyncSessionLocal() as db:
        t = await db.get(Task, task_id)
        assert t.status == TaskStatus.IN_REVIEW
        assert await flag_svc.has_flag(db, task_id, TaskFlagType.DELAYED) is True


async def test_scanner_idempotent_on_already_flagged(actors, monkeypatch):
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.domains.notifications.service.enqueue_push",
        lambda **kw: None,
    )
    task_id = await _make_overdue_task(actors, status=TaskStatus.IN_PROGRESS)
    await deadline_check._do_check_overdue()
    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(TaskFlag).where(
                TaskFlag.task_id == task_id,
                TaskFlag.flag_type == TaskFlagType.DELAYED,
            )
        )
        first = rows.scalars().all()
        assert len(first) == 1
    await deadline_check._do_check_overdue()
    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(TaskFlag).where(
                TaskFlag.task_id == task_id,
                TaskFlag.flag_type == TaskFlagType.DELAYED,
            )
        )
        second = rows.scalars().all()
        assert len(second) == 1  # no duplicate


async def test_review_blocked_when_delayed_no_request(actors, stubs):
    """Forward transition (IN_PROGRESS → REVIEW) blocked when DELAYED active
    without overdue_reason or DeadlineChangeRequest."""
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="t",
            creator_id=actors["creator"],
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id, user_id=actors["e1"], status=TaskStatus.COMPLETED))
        await flag_svc.set_flag(db, task_id=task_id, flag_type=TaskFlagType.DELAYED)
        await db.commit()

    creator = await _get(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/status", json={"status": "in_review"})
        assert r.status_code == 400
        assert "delayed" in r.json()["detail"].lower()
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_review_allowed_when_delayed_with_inline_reason(actors, stubs):
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="t",
            creator_id=actors["creator"],
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id, user_id=actors["e1"], status=TaskStatus.COMPLETED))
        await flag_svc.set_flag(db, task_id=task_id, flag_type=TaskFlagType.DELAYED)
        await db.commit()

    creator = await _get(actors["creator"])
    client = await _client_for(creator)
    new_dl = (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/status",
            json={
                "status": "in_review",
                "overdue_reason": "Resource shortage — late",
                "proposed_deadline": new_dl,
            },
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_review_allowed_when_delayed_with_pending_request(actors, stubs):
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="t",
            creator_id=actors["creator"],
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id, user_id=actors["e1"], status=TaskStatus.COMPLETED))
        await flag_svc.set_flag(db, task_id=task_id, flag_type=TaskFlagType.DELAYED)
        db.add(DeadlineChangeRequest(
            task_id=task_id,
            proposer_id=actors["e1"],
            new_deadline=datetime.now(timezone.utc) + timedelta(days=3),
            reason="Need more time",
            status=DeadlineRequestStatus.PENDING,
        ))
        await db.commit()

    creator = await _get(actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/status", json={"status": "in_review"})
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
