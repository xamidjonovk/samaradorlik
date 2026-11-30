"""Task cancellation endpoint (projects-3gl / TASK_FLOW.md §4 + §12)."""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.notifications.models import (
    Notification,
    NotificationSendLog,
)
from app.domains.tasks import api as tasks_api
from app.domains.tasks.models import Task, TaskAssignee, TaskStatus
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def cancel_actors():
    rahbar_id = uuid.uuid4()
    creator_id = uuid.uuid4()
    a1 = uuid.uuid4()
    a2 = uuid.uuid4()
    xodim_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"r_{rahbar_id.hex[:6]}", id=rahbar_id, email=f"r_{rahbar_id.hex[:6]}@t.test",
                 full_name="Rahbar", hashed_password="x", role=Role.RAHBAR, score=0),
            User(username=f"c_{creator_id.hex[:6]}", id=creator_id, email=f"c_{creator_id.hex[:6]}@t.test",
                 full_name="Creator", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0),
            User(username=f"a1_{a1.hex[:6]}", id=a1, email=f"a1_{a1.hex[:6]}@t.test",
                 full_name="Assignee 1", hashed_password="x", role=Role.XODIM, score=0),
            User(username=f"a2_{a2.hex[:6]}", id=a2, email=f"a2_{a2.hex[:6]}@t.test",
                 full_name="Assignee 2", hashed_password="x", role=Role.XODIM, score=0),
            User(username=f"x_{xodim_id.hex[:6]}", id=xodim_id, email=f"x_{xodim_id.hex[:6]}@t.test",
                 full_name="Random Xodim", hashed_password="x", role=Role.XODIM, score=0),
        ])
        await db.commit()
    yield {"rahbar": rahbar_id, "creator": creator_id, "a1": a1, "a2": a2, "xodim": xodim_id}
    async with AsyncSessionLocal() as db:
        all_uids = [rahbar_id, creator_id, a1, a2, xodim_id]
        await db.execute(delete(NotificationSendLog).where(
            NotificationSendLog.recipient_user_id.in_(all_uids)
        ))
        await db.execute(delete(Notification).where(Notification.user_id.in_(all_uids)))
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(all_uids)))
        rows = await db.execute(select(Task.id).where(Task.creator_id == creator_id))
        for (tid,) in rows.all():
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(all_uids)))
        await db.commit()


@pytest.fixture
def captured(monkeypatch):
    pushes: list[dict] = []
    cancelled_events: list[dict] = []
    monkeypatch.setattr(
        "app.domains.notifications.consumer.enqueue_push",
        lambda **kw: pushes.append(kw),
    )
    monkeypatch.setattr(
        "app.domains.notifications.consumer.kafka_publish_notification",
        AsyncMock(return_value=None),
    )

    async def fake_pub(**kw):
        cancelled_events.append(kw)
    monkeypatch.setattr(tasks_api, "publish_task_cancelled", fake_pub)
    return {"pushes": pushes, "cancelled": cancelled_events}


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _make_task(creator_id: uuid.UUID, assignees: list[uuid.UUID]) -> uuid.UUID:
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="cancel target",
            creator_id=creator_id, status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        for uid in assignees:
            db.add(TaskAssignee(task_id=task_id, user_id=uid, status=TaskStatus.IN_PROGRESS))
        await db.commit()
    return task_id


async def _get(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def test_rahbar_can_cancel_task(cancel_actors, captured):
    task_id = await _make_task(cancel_actors["creator"], [cancel_actors["a1"], cancel_actors["a2"]])
    rahbar = await _get(cancel_actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/cancel",
            json={"reason": "Topshiriq endi kerak emas"},
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "cancelled"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        t = await db.get(Task, task_id)
        assert t.status == TaskStatus.CANCELLED
        assert t.cancellation_reason == "Topshiriq endi kerak emas"
        assert t.cancelled_at is not None
        assert t.cancelled_by == cancel_actors["rahbar"]

    # Notifies creator + 2 assignees (rahbar herself excluded)
    pushed_uids = {str(c["user_id"]) for c in captured["pushes"]}
    assert str(cancel_actors["creator"]) in pushed_uids
    assert str(cancel_actors["a1"]) in pushed_uids
    assert str(cancel_actors["a2"]) in pushed_uids
    assert str(cancel_actors["rahbar"]) not in pushed_uids
    for c in captured["pushes"]:
        assert c["event_type"] == "task.cancelled"

    assert len(captured["cancelled"]) == 1
    ev = captured["cancelled"][0]
    assert ev["task_id"] == str(task_id)
    assert ev["reason"] == "Topshiriq endi kerak emas"


async def test_bolim_boshlighi_can_cancel(cancel_actors, captured):
    task_id = await _make_task(cancel_actors["creator"], [cancel_actors["a1"]])
    creator = await _get(cancel_actors["creator"])  # creator is BOLIM_BOSHLIGHI
    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/cancel",
            json={"reason": "Boshqa loyihaga ulandik"},
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_xodim_cannot_cancel(cancel_actors, captured):
    task_id = await _make_task(cancel_actors["creator"], [cancel_actors["a1"]])
    xodim = await _get(cancel_actors["xodim"])
    client = await _client_for(xodim)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/cancel",
            json={"reason": "ikki marta yozildi"},
        )
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_cannot_cancel_done_task(cancel_actors, captured):
    task_id = await _make_task(cancel_actors["creator"], [cancel_actors["a1"]])
    async with AsyncSessionLocal() as db:
        t = await db.get(Task, task_id)
        t.status = TaskStatus.COMPLETED
        await db.commit()
    rahbar = await _get(cancel_actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/cancel",
            json={"reason": "tugagan"},
        )
        assert r.status_code == 400
        assert "completed" in r.json()["detail"].lower()
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_cannot_double_cancel(cancel_actors, captured):
    task_id = await _make_task(cancel_actors["creator"], [cancel_actors["a1"]])
    rahbar = await _get(cancel_actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r1 = await client.post(
            f"/v1/tasks/{task_id}/cancel", json={"reason": "first"},
        )
        assert r1.status_code == 200
        r2 = await client.post(
            f"/v1/tasks/{task_id}/cancel", json={"reason": "second"},
        )
        assert r2.status_code == 400
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_cancel_writes_audit_log(cancel_actors, captured):
    task_id = await _make_task(cancel_actors["creator"], [cancel_actors["a1"]])
    rahbar = await _get(cancel_actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/cancel", json={"reason": "audit-trail check"},
        )
        assert r.status_code == 200
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(AuditLog).where(
                AuditLog.entity_type == "task",
                AuditLog.entity_id == str(task_id),
                AuditLog.action == "cancelled",
            )
        )
        logs = rows.scalars().all()
        assert len(logs) == 1
        assert logs[0].new_data["reason"] == "audit-trail check"
        assert logs[0].user_id == cancel_actors["rahbar"]


async def test_short_reason_rejected(cancel_actors, captured):
    task_id = await _make_task(cancel_actors["creator"], [cancel_actors["a1"]])
    rahbar = await _get(cancel_actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/cancel", json={"reason": "x"},
        )
        assert r.status_code == 422
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
