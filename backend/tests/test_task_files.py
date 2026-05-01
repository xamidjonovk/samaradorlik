"""Task file uploads + send-for-review attachment_ids (projects-f9cv.1)."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.tasks import api as tasks_api
from app.domains.tasks.models import (
    Task,
    TaskAssignee,
    TaskFile,
    TaskStatus,
)
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def file_actors():
    creator_id = uuid.uuid4()
    executor_id = uuid.uuid4()
    stranger_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"c_{creator_id.hex[:6]}", id=creator_id, email=f"c_{creator_id.hex[:6]}@t.test",
                 full_name="Creator", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0),
            User(username=f"e_{executor_id.hex[:6]}", id=executor_id, email=f"e_{executor_id.hex[:6]}@t.test",
                 full_name="Executor", hashed_password="x", role=Role.XODIM, score=0),
            User(username=f"s_{stranger_id.hex[:6]}", id=stranger_id, email=f"s_{stranger_id.hex[:6]}@t.test",
                 full_name="Stranger", hashed_password="x", role=Role.XODIM, score=0),
        ])
        await db.commit()
    yield {"creator": creator_id, "executor": executor_id, "stranger": stranger_id}
    async with AsyncSessionLocal() as db:
        all_uids = [creator_id, executor_id, stranger_id]
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(all_uids)))
        rows = await db.execute(select(Task.id).where(Task.creator_id == creator_id))
        for (tid,) in rows.all():
            await db.execute(delete(TaskFile).where(TaskFile.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(all_uids)))
        await db.commit()


@pytest.fixture
def fake_minio(monkeypatch):
    """Stub MinIO put/presign/delete — tests run without a live bucket."""
    stored: dict[str, bytes] = {}
    monkeypatch.setattr(tasks_api, "put_object", lambda key, data, ct: stored.update({key: data}))
    monkeypatch.setattr(tasks_api, "presigned_get_url", lambda key, expires_seconds=3600: f"https://stub/{key}")
    monkeypatch.setattr(tasks_api, "delete_object", lambda key: stored.pop(key, None))
    return stored


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _make_task(creator_id: uuid.UUID, assignee_id: uuid.UUID) -> uuid.UUID:
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="upload target",
            creator_id=creator_id, status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id, user_id=assignee_id, status=TaskStatus.IN_PROGRESS))
        await db.commit()
    return task_id


async def _get(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def test_executor_uploads_file(file_actors, fake_minio):
    task_id = await _make_task(file_actors["creator"], file_actors["executor"])
    executor = await _get(file_actors["executor"])
    client = await _client_for(executor)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/files",
            files={"file": ("report.txt", b"hello world", "text/plain")},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["filename"] == "report.txt"
        assert body["size_bytes"] == 11
        assert body["user_id"] == str(file_actors["executor"])
        file_id = body["id"]
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        row = await db.get(TaskFile, uuid.UUID(file_id))
        assert row is not None
        assert row.minio_key in fake_minio
        assert fake_minio[row.minio_key] == b"hello world"


async def test_stranger_cannot_upload(file_actors, fake_minio):
    task_id = await _make_task(file_actors["creator"], file_actors["executor"])
    stranger = await _get(file_actors["stranger"])
    client = await _client_for(stranger)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/files",
            files={"file": ("x.txt", b"nope", "text/plain")},
        )
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_send_for_review_with_attachment_ids(file_actors, fake_minio, monkeypatch):
    task_id = await _make_task(file_actors["creator"], file_actors["executor"])

    async def noop(**_):
        return None
    monkeypatch.setattr(tasks_api, "publish_task_status_changed", noop)

    executor = await _get(file_actors["executor"])
    client = await _client_for(executor)
    try:
        up = await client.post(
            f"/v1/tasks/{task_id}/files",
            files={"file": ("review.pdf", b"PDF-bytes", "application/pdf")},
        )
        assert up.status_code == 201, up.text
        file_id = up.json()["id"]

        r = await client.post(
            f"/v1/tasks/{task_id}/status",
            json={
                "status": "in_review",
                "comment": "Bajardim, ko'rib chiqing",
                "attachment_ids": [file_id],
            },
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "in_review"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(AuditLog).where(
                AuditLog.entity_id == str(task_id),
                AuditLog.action == "status_changed",
            )
        )
        log = rows.scalars().first()
        assert log is not None
        assert log.new_data["comment"] == "Bajardim, ko'rib chiqing"
        assert log.new_data["attachment_ids"] == [file_id]


async def test_attachment_ids_must_belong_to_task(file_actors, fake_minio, monkeypatch):
    task_id = await _make_task(file_actors["creator"], file_actors["executor"])

    async def noop(**_):
        return None
    monkeypatch.setattr(tasks_api, "publish_task_status_changed", noop)

    executor = await _get(file_actors["executor"])
    client = await _client_for(executor)
    try:
        bogus = uuid.uuid4()
        r = await client.post(
            f"/v1/tasks/{task_id}/status",
            json={"status": "in_review", "attachment_ids": [str(bogus)]},
        )
        assert r.status_code == 400
        assert "attachment_ids" in r.json()["detail"]
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_uploader_can_delete_file(file_actors, fake_minio):
    task_id = await _make_task(file_actors["creator"], file_actors["executor"])
    executor = await _get(file_actors["executor"])
    client = await _client_for(executor)
    try:
        up = await client.post(
            f"/v1/tasks/{task_id}/files",
            files={"file": ("doc.txt", b"abc", "text/plain")},
        )
        file_id = up.json()["id"]
        r = await client.delete(f"/v1/tasks/{task_id}/files/{file_id}")
        assert r.status_code == 204
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        row = await db.get(TaskFile, uuid.UUID(file_id))
        assert row is None


async def test_non_uploader_cannot_delete(file_actors, fake_minio):
    task_id = await _make_task(file_actors["creator"], file_actors["executor"])
    executor = await _get(file_actors["executor"])
    creator = await _get(file_actors["creator"])

    client = await _client_for(executor)
    try:
        up = await client.post(
            f"/v1/tasks/{task_id}/files",
            files={"file": ("doc.txt", b"abc", "text/plain")},
        )
        file_id = up.json()["id"]
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    client = await _client_for(creator)  # creator != uploader, also not super_admin
    try:
        r = await client.delete(f"/v1/tasks/{task_id}/files/{file_id}")
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
