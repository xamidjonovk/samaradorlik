"""Per-task WebSocket channel for comment fan-out (projects-2jnn.3).

Covers the broadcast registry primitives + subscribe authz used by the WS
endpoint. The Kafka→WS consumer wiring is exercised at integration time;
here we lock in the in-memory contract so a regression in the registry or
authz check fails fast.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete

from app.api.v1.ws import _can_view_task
from app.domains.tasks.models import Task, TaskAssignee, TaskStatus
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.shared.kafka import ws_client


pytestmark = pytest.mark.asyncio


class _FakeWS:
    def __init__(self):
        self.sent: list[dict] = []
        self.fail = False

    async def send_json(self, msg: dict) -> None:
        if self.fail:
            raise RuntimeError("dead socket")
        self.sent.append(msg)


async def test_broadcast_to_task_delivers_only_to_subscribers():
    task_id = f"t-{uuid.uuid4()}"
    other_task_id = f"t-{uuid.uuid4()}"
    a, b, c = _FakeWS(), _FakeWS(), _FakeWS()

    ws_client.subscribe_task(task_id, a)
    ws_client.subscribe_task(task_id, b)
    ws_client.subscribe_task(other_task_id, c)

    try:
        await ws_client.broadcast_to_task(task_id, {"event": "x"})
    finally:
        ws_client.unsubscribe_task(task_id, a)
        ws_client.unsubscribe_task(task_id, b)
        ws_client.unsubscribe_task(other_task_id, c)

    assert a.sent == [{"event": "x"}]
    assert b.sent == [{"event": "x"}]
    assert c.sent == []


async def test_broadcast_to_task_drops_dead_socket():
    task_id = f"t-{uuid.uuid4()}"
    alive, dead = _FakeWS(), _FakeWS()
    dead.fail = True

    ws_client.subscribe_task(task_id, alive)
    ws_client.subscribe_task(task_id, dead)

    try:
        await ws_client.broadcast_to_task(task_id, {"event": "x"})
    finally:
        ws_client.unsubscribe_task(task_id, alive)

    assert alive.sent == [{"event": "x"}]
    assert dead not in ws_client._task_connections.get(task_id, set())


async def test_unregister_ws_clears_task_subs():
    task_id = f"t-{uuid.uuid4()}"
    ws = _FakeWS()
    ws_client.register_ws("user-x", None, ws)
    ws_client.subscribe_task(task_id, ws)

    ws_client.unregister_ws("user-x", None, ws)

    assert ws not in ws_client._task_connections.get(task_id, set())
    assert ws not in ws_client._user_connections.get("user-x", set())


@pytest.fixture
async def task_actors():
    creator_id = uuid.uuid4()
    executor_id = uuid.uuid4()
    stranger_id = uuid.uuid4()
    admin_id = uuid.uuid4()
    task_id = uuid.uuid4()

    async with AsyncSessionLocal() as db:
        db.add_all([
            User(id=creator_id, username=f"wcc_{creator_id.hex[:6]}",
                 email=f"wcc_{creator_id.hex[:6]}@t.test", full_name="Creator",
                 hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0,
                 is_active=True),
            User(id=executor_id, username=f"wce_{executor_id.hex[:6]}",
                 email=f"wce_{executor_id.hex[:6]}@t.test", full_name="Executor",
                 hashed_password="x", role=Role.XODIM, score=0, is_active=True),
            User(id=stranger_id, username=f"wcs_{stranger_id.hex[:6]}",
                 email=f"wcs_{stranger_id.hex[:6]}@t.test", full_name="Stranger",
                 hashed_password="x", role=Role.XODIM, score=0, is_active=True),
            User(id=admin_id, username=f"wca_{admin_id.hex[:6]}",
                 email=f"wca_{admin_id.hex[:6]}@t.test", full_name="Admin",
                 hashed_password="x", role=Role.SUPER_ADMIN, score=0,
                 is_active=True),
        ])
        await db.flush()
        db.add(Task(
            id=task_id, title="ws subscribe target",
            creator_id=creator_id, status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        db.add(TaskAssignee(
            task_id=task_id, user_id=executor_id,
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.commit()
    yield {
        "creator_id": creator_id,
        "executor_id": executor_id,
        "stranger_id": stranger_id,
        "admin_id": admin_id,
        "task_id": task_id,
    }
    async with AsyncSessionLocal() as db:
        await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == task_id))
        await db.execute(delete(Task).where(Task.id == task_id))
        await db.execute(delete(User).where(User.id.in_(
            [creator_id, executor_id, stranger_id, admin_id]
        )))
        await db.commit()


async def _user(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def test_can_view_task_creator(task_actors):
    user = await _user(task_actors["creator_id"])
    async with AsyncSessionLocal() as db:
        assert await _can_view_task(db, str(task_actors["task_id"]), user) is True


async def test_can_view_task_assignee(task_actors):
    user = await _user(task_actors["executor_id"])
    async with AsyncSessionLocal() as db:
        assert await _can_view_task(db, str(task_actors["task_id"]), user) is True


async def test_can_view_task_stranger_denied(task_actors):
    user = await _user(task_actors["stranger_id"])
    async with AsyncSessionLocal() as db:
        assert await _can_view_task(db, str(task_actors["task_id"]), user) is False


async def test_can_view_task_super_admin(task_actors):
    user = await _user(task_actors["admin_id"])
    async with AsyncSessionLocal() as db:
        assert await _can_view_task(db, str(task_actors["task_id"]), user) is True


async def test_can_view_task_invalid_uuid(task_actors):
    user = await _user(task_actors["creator_id"])
    async with AsyncSessionLocal() as db:
        assert await _can_view_task(db, "not-a-uuid", user) is False


async def test_can_view_task_missing_task(task_actors):
    user = await _user(task_actors["creator_id"])
    async with AsyncSessionLocal() as db:
        assert await _can_view_task(db, str(uuid.uuid4()), user) is False
