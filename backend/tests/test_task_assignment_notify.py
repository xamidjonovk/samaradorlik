"""Task assignment → notification fan-out (projects-z1f / v1y / b3w).

Covers:
- POST /tasks enqueues task.assigned FCM push for every assignee.
- GET /tasks/{id} surfaces per-assignee notification_outcome (pending vs sent).
- GET /tasks (creator role) returns tasks the user created, even when not
  assigned to them.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

# Force every domain's ORM to register before SQLAlchemy resolves
# string-based relationships during the first query.
import app.main as app_main  # noqa: F401
from app.domains.auth.deps import get_current_user
from app.domains.notifications.models import (
    NotificationPolicy,
    NotificationSendLog,
    NotificationSendOutcome,
    NotificationSendSource,
    PushPriority,
)
from app.domains.tasks import api as tasks_api
from app.domains.tasks.models import Task, TaskAssignee
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def actors():
    creator_id = uuid.uuid4()
    a1 = uuid.uuid4()
    a2 = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"tn_c_{creator_id.hex[:6]}", id=creator_id, email=f"tn_c_{creator_id.hex[:6]}@t.test",
                full_name="Creator", hashed_password="x",
                role=Role.RAHBAR, score=0,
            ),
            User(username=f"tn_a1_{a1.hex[:6]}", id=a1, email=f"tn_a1_{a1.hex[:6]}@t.test",
                full_name="Assignee One", hashed_password="x",
                role=Role.XODIM, score=0,
            ),
            User(username=f"tn_a2_{a2.hex[:6]}", id=a2, email=f"tn_a2_{a2.hex[:6]}@t.test",
                full_name="Assignee Two", hashed_password="x",
                role=Role.XODIM, score=0,
            ),
        ])
        await db.commit()
    yield {"creator_id": creator_id, "a1": a1, "a2": a2}
    async with AsyncSessionLocal() as db:
        await db.execute(
            delete(NotificationSendLog).where(
                NotificationSendLog.recipient_user_id.in_([a1, a2])
            )
        )
        # tasks + assignees cleaned via cascade on user delete? assignees has
        # no ondelete on user_id — purge tasks first, then users.
        task_rows = await db.execute(
            Task.__table__.select().where(Task.creator_id == creator_id)
        )
        for row in task_rows:
            await db.execute(
                delete(TaskAssignee).where(TaskAssignee.task_id == row.id)
            )
            await db.execute(delete(Task).where(Task.id == row.id))
        await db.execute(delete(User).where(User.id.in_([creator_id, a1, a2])))
        await db.commit()


@pytest.fixture
def captured_pushes(monkeypatch):
    """Capture enqueue_push args without touching Celery.

    Patches are applied on the notifications consumer module (the publisher
    seam handler) — tasks.api emits NotificationEvent, the consumer
    materializes it via these symbols.
    """
    calls: list[dict] = []
    monkeypatch.setattr(
        "app.domains.notifications.consumer.enqueue_push",
        lambda **kw: calls.append(kw),
    )
    monkeypatch.setattr(
        "app.domains.notifications.consumer.kafka_publish_notification",
        AsyncMock(return_value=None),
    )
    return calls


async def _user(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_create_task_enqueues_push_for_each_assignee(actors, captured_pushes):
    creator = await _user(actors["creator_id"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            "/v1/tasks",
            json={
                "title": "Hisobot tayyorlash",
                "description": "Choraklik hisobot",
                "type": "simple",
                "priority": "low",
                "assignee_ids": [str(actors["a1"]), str(actors["a2"])],
            },
        )
        assert r.status_code == 201, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    pushed = {str(c["user_id"]): c for c in captured_pushes}
    assert str(actors["a1"]) in pushed
    assert str(actors["a2"]) in pushed
    for c in captured_pushes:
        assert c["event_type"] == "task.assigned"
        assert c["source"] == NotificationSendSource.SYSTEM
        # All task priorities (HIGH/MEDIUM/LOW) must push — see priority='low'
        # above; absence here would mean the policy is gating push by priority.


async def test_get_task_reports_notification_delivery(actors, captured_pushes):
    creator = await _user(actors["creator_id"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            "/v1/tasks",
            json={
                "title": "Send-log test",
                "type": "simple",
                "priority": "medium",
                "assignee_ids": [str(actors["a1"]), str(actors["a2"])],
            },
        )
        assert r.status_code == 201, r.text
        task_id = r.json()["id"]

        # Pending until Celery (which we stubbed) writes a send log.
        first = await client.get(f"/v1/tasks/{task_id}")
        assert first.status_code == 200
        outcomes = {a["user_id"]: a["notification_outcome"] for a in first.json()["assignees"]}
        assert outcomes[str(actors["a1"])] == "pending"
        assert outcomes[str(actors["a2"])] == "pending"

        # Simulate Celery worker writing a send log row for a1 only.
        async with AsyncSessionLocal() as db:
            db.add(
                NotificationSendLog(
                    event_type="task.assigned",
                    source=NotificationSendSource.SYSTEM,
                    sender_id=creator.id,
                    recipient_user_id=actors["a1"],
                    recipient_count=1,
                    success_count=1,
                    failed_count=0,
                    revoked_count=0,
                    outcome=NotificationSendOutcome.SENT,
                )
            )
            await db.commit()

        second = await client.get(f"/v1/tasks/{task_id}")
        assert second.status_code == 200
        body = {a["user_id"]: a for a in second.json()["assignees"]}
        assert body[str(actors["a1"])]["notification_outcome"] == "sent"
        assert body[str(actors["a1"])]["notification_at"] is not None
        # a2 still has no log row.
        assert body[str(actors["a2"])]["notification_outcome"] == "pending"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_creator_sees_self_created_tasks_in_list(actors, captured_pushes):
    """Department-head creator with no assignment to the task must still see it.

    BOLIM_BOSHLIGHI has TASK_CREATE permission *and* falls under the role-based
    list filter — exactly the case bug projects-b3w fixes.
    """
    async with AsyncSessionLocal() as db:
        creator_row = await db.get(User, actors["creator_id"])
        creator_row.role = Role.BOLIM_BOSHLIGHI
        # Use a department the creator does NOT belong to so the dept branch
        # of the OR-filter cannot mask the creator-id branch.
        creator_row.department_id = None
        await db.commit()

    creator = await _user(actors["creator_id"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            "/v1/tasks",
            json={
                "title": "Monitor-only task",
                "type": "simple",
                "priority": "high",
                "assignee_ids": [str(actors["a1"])],
            },
        )
        assert r.status_code == 201, r.text
        task_id = r.json()["id"]

        lst = await client.get("/v1/tasks")
        assert lst.status_code == 200
        ids = {t["id"] for t in lst.json()["items"]}
        assert task_id in ids, "creator must see tasks they created"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_task_assigned_seed_policy_present_and_enabled():
    """projects-29d: seed must keep task.assigned enabled so push fires."""
    async with AsyncSessionLocal() as db:
        p = await db.get(NotificationPolicy, "task.assigned")
    assert p is not None
    assert p.enabled is True
    # Priority defaults to HIGH per migration; mapping to FCM still works at
    # NORMAL/LOW too — covered in test_push_sender parametrized test.
    assert p.priority in (PushPriority.HIGH, PushPriority.NORMAL, PushPriority.LOW)
