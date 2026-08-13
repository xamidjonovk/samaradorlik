"""Task source catalogue (admin CRUD) + surfacing on the task ticket.

Run inside api container:
    docker exec hokimiyat_api pytest -v tests/test_task_sources.py
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.notifications.models import Notification, NotificationSendLog
from app.domains.task_sources.models import TaskSource
from app.domains.tasks import api as tasks_api
from app.domains.tasks.models import Task, TaskApproval, TaskAssignee, TaskStatus
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def actors(monkeypatch):
    # POST /tasks fans out to Kafka + notifications; neither is under test here.
    monkeypatch.setattr(tasks_api.notifier, "publish", AsyncMock(return_value=None))

    admin_id = uuid.uuid4()
    xodim_id = uuid.uuid4()
    source_ids: list[uuid.UUID] = []
    task_ids: list[uuid.UUID] = []

    async with AsyncSessionLocal() as db:
        db.add_all([
            User(
                id=admin_id,
                username=f"ts_adm_{admin_id.hex[:6]}",
                email=f"ts_adm_{admin_id.hex[:6]}@t.test",
                full_name="TS Admin",
                hashed_password="x",
                role=Role.SUPER_ADMIN,
                score=0,
            ),
            User(
                id=xodim_id,
                username=f"ts_xod_{xodim_id.hex[:6]}",
                email=f"ts_xod_{xodim_id.hex[:6]}@t.test",
                full_name="TS Xodim",
                hashed_password="x",
                role=Role.XODIM,
                score=0,
            ),
        ])
        await db.commit()

    yield {
        "admin": admin_id,
        "xodim": xodim_id,
        "sources": source_ids,
        "tasks": task_ids,
    }

    async with AsyncSessionLocal() as db:
        ids = [admin_id, xodim_id]
        await db.execute(delete(NotificationSendLog).where(
            NotificationSendLog.recipient_user_id.in_(ids)
        ))
        await db.execute(delete(Notification).where(Notification.user_id.in_(ids)))
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(ids)))
        rows = await db.execute(select(Task.id).where(Task.creator_id.in_(ids)))
        for (tid,) in rows.all():
            await db.execute(delete(TaskApproval).where(TaskApproval.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
        await db.execute(delete(Task).where(Task.creator_id.in_(ids)))
        await db.execute(delete(TaskSource).where(TaskSource.id.in_(source_ids)))
        await db.execute(delete(User).where(User.id.in_(ids)))
        await db.commit()


async def _client_for(user_id: uuid.UUID) -> AsyncClient:
    async with AsyncSessionLocal() as db:
        user = await db.get(User, user_id)
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _release() -> None:
    app.dependency_overrides.pop(get_current_user, None)


async def test_admin_crud_roundtrip(actors):
    """Create → appears in list → rename → delete."""
    name = f"Manba {uuid.uuid4().hex[:8]}"
    client = await _client_for(actors["admin"])
    try:
        r = await client.post("/v1/task-sources", json={"name": name})
        assert r.status_code == 201, r.text
        created = r.json()
        source_id = created["id"]
        actors["sources"].append(uuid.UUID(source_id))
        assert created["name"] == name
        assert created["task_count"] == 0

        r = await client.get("/v1/task-sources")
        assert r.status_code == 200
        assert source_id in {s["id"] for s in r.json()}

        renamed = f"{name} yangi"
        r = await client.patch(f"/v1/task-sources/{source_id}", json={"name": renamed})
        assert r.status_code == 200, r.text
        assert r.json()["name"] == renamed

        r = await client.delete(f"/v1/task-sources/{source_id}")
        assert r.status_code == 204, r.text

        r = await client.get("/v1/task-sources")
        assert source_id not in {s["id"] for s in r.json()}
    finally:
        await client.aclose()
        _release()


async def test_duplicate_name_rejected_case_insensitively(actors):
    name = f"Murojaat {uuid.uuid4().hex[:8]}"
    client = await _client_for(actors["admin"])
    try:
        r = await client.post("/v1/task-sources", json={"name": name})
        assert r.status_code == 201, r.text
        actors["sources"].append(uuid.UUID(r.json()["id"]))

        r = await client.post("/v1/task-sources", json={"name": name.upper()})
        assert r.status_code == 409, r.text
    finally:
        await client.aclose()
        _release()


async def test_non_admin_cannot_write_but_can_read(actors):
    """The create-task dropdown needs the list for every authenticated user."""
    client = await _client_for(actors["xodim"])
    try:
        r = await client.post("/v1/task-sources", json={"name": "Ruxsatsiz"})
        assert r.status_code == 403, r.text

        r = await client.get("/v1/task-sources")
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        _release()


async def test_delete_blocked_while_a_task_references_it(actors):
    source_id = uuid.uuid4()
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(TaskSource(id=source_id, name=f"Band {source_id.hex[:8]}"))
        await db.flush()
        db.add(Task(
            id=task_id,
            title="Manbali topshiriq",
            creator_id=actors["admin"],
            source_id=source_id,
            status=TaskStatus.CREATED,
        ))
        await db.commit()
    actors["sources"].append(source_id)
    actors["tasks"].append(task_id)

    client = await _client_for(actors["admin"])
    try:
        r = await client.delete(f"/v1/task-sources/{source_id}")
        assert r.status_code == 409, r.text

        r = await client.get("/v1/task-sources", params={"with_counts": "true"})
        row = next(s for s in r.json() if s["id"] == str(source_id))
        assert row["task_count"] == 1

        # Without the flag the aggregate is skipped entirely.
        r = await client.get("/v1/task-sources")
        row = next(s for s in r.json() if s["id"] == str(source_id))
        assert row["task_count"] == 0
    finally:
        await client.aclose()
        _release()


async def test_task_ticket_carries_source_name(actors):
    """TaskOut resolves source_name off the eager-loaded relationship."""
    source_id = uuid.uuid4()
    source_name = f"Vazirlar Mahkamasi {source_id.hex[:6]}"
    with_source = uuid.uuid4()
    without_source = uuid.uuid4()

    async with AsyncSessionLocal() as db:
        db.add(TaskSource(id=source_id, name=source_name))
        await db.flush()
        db.add_all([
            Task(
                id=with_source,
                title="Manbali",
                creator_id=actors["admin"],
                source_id=source_id,
                status=TaskStatus.CREATED,
            ),
            Task(
                id=without_source,
                title="Manbasiz",
                creator_id=actors["admin"],
                status=TaskStatus.CREATED,
            ),
        ])
        await db.commit()
    actors["sources"].append(source_id)
    actors["tasks"].extend([with_source, without_source])

    client = await _client_for(actors["admin"])
    try:
        r = await client.get(f"/v1/tasks/{with_source}")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["source_id"] == str(source_id)
        assert body["source_name"] == source_name

        r = await client.get(f"/v1/tasks/{without_source}")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["source_id"] is None
        assert body["source_name"] is None
    finally:
        await client.aclose()
        _release()


async def test_create_task_persists_source_and_returns_name(actors):
    """POST /tasks is the one path where the Task is already identity-mapped
    when _load_task_query re-fetches it — assert the eager load still lands."""
    source_id = uuid.uuid4()
    source_name = f"Fuqaro murojaati {source_id.hex[:6]}"
    async with AsyncSessionLocal() as db:
        db.add(TaskSource(id=source_id, name=source_name))
        await db.commit()
    actors["sources"].append(source_id)

    client = await _client_for(actors["admin"])
    try:
        r = await client.post("/v1/tasks", json={
            "title": "Manbali yangi topshiriq",
            "assignee_ids": [str(actors["xodim"])],
            "source_id": str(source_id),
        })
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["source_id"] == str(source_id)
        assert body["source_name"] == source_name
        actors["tasks"].append(uuid.UUID(body["id"]))

        # And it survives a fresh read.
        r = await client.get(f"/v1/tasks/{body['id']}")
        assert r.json()["source_name"] == source_name
    finally:
        await client.aclose()
        _release()


async def test_create_task_rejects_unknown_source(actors):
    client = await _client_for(actors["admin"])
    try:
        r = await client.post("/v1/tasks", json={
            "title": "Noma'lum manba",
            "assignee_ids": [str(actors["xodim"])],
            "source_id": str(uuid.uuid4()),
        })
        assert r.status_code == 400, r.text
        assert "manba" in r.json()["detail"].lower()
    finally:
        await client.aclose()
        _release()


async def test_source_stats_separates_review_from_in_progress(actors):
    """A submitted task moves from Jarayonda to its own Tekshiruvda bucket."""
    source_id = uuid.uuid4()
    statuses = [
        TaskStatus.IN_PROGRESS,
        TaskStatus.IN_REVIEW,
        TaskStatus.COMPLETED,
    ]
    async with AsyncSessionLocal() as db:
        db.add(TaskSource(id=source_id, name=f"Review source {source_id.hex[:6]}"))
        await db.flush()
        for status in statuses:
            task_id = uuid.uuid4()
            db.add(Task(
                id=task_id,
                title=f"Source bucket {status.value}",
                creator_id=actors["admin"],
                source_id=source_id,
                status=status,
            ))
            actors["tasks"].append(task_id)
        await db.commit()
    actors["sources"].append(source_id)

    client = await _client_for(actors["admin"])
    try:
        response = await client.get("/v1/tasks/source-stats")
        assert response.status_code == 200, response.text
        row = next(
            item for item in response.json()["items"]
            if item["source_id"] == str(source_id)
        )
        assert row["total"] == 3
        assert row["completed"] == 1
        assert row["in_review"] == 1
        assert row["in_progress"] == 1

        drilldown = await client.get(
            "/v1/tasks",
            params={"source_id": str(source_id), "bucket": "in_review", "scope": "auto"},
        )
        assert drilldown.status_code == 200, drilldown.text
        assert drilldown.json()["total"] == 1
        assert drilldown.json()["items"][0]["status"] == "in_review"
    finally:
        await client.aclose()
        _release()
