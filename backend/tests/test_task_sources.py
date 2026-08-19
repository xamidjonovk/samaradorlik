"""Task source catalogue (admin CRUD) + surfacing on the task ticket.

Run inside api container:
    docker exec hokimiyat_api pytest -v tests/test_task_sources.py
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from fastapi import Depends
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.notifications.models import Notification, NotificationSendLog
from app.domains.task_sources.models import TaskSource
from app.domains.tasks import api as tasks_api
from app.domains.tasks.models import (
    Task,
    TaskApproval,
    TaskAssignee,
    TaskFile,
    TaskFlag,
    TaskFlagType,
    TaskStatus,
)
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal, get_db

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def actors(monkeypatch):
    # POST /tasks fans out to Kafka + notifications; neither is under test here.
    monkeypatch.setattr(tasks_api.notifier, "publish", AsyncMock(return_value=None))

    admin_id = uuid.uuid4()
    xodim_id = uuid.uuid4()
    extra_user_ids: list[uuid.UUID] = []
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
        "extra_users": extra_user_ids,
    }

    async with AsyncSessionLocal() as db:
        ids = [admin_id, xodim_id, *extra_user_ids]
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
    async def _current_user(db=Depends(get_db)):
        return await db.get(User, user_id)

    app.dependency_overrides[get_current_user] = _current_user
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


async def test_new_tasks_receive_increasing_human_numbers(actors):
    client = await _client_for(actors["admin"])
    try:
        first = await client.post(
            "/v1/tasks",
            json={
                "title": "Ketma-ket raqam birinchi",
                "assignee_ids": [str(actors["xodim"])],
            },
        )
        second = await client.post(
            "/v1/tasks",
            json={
                "title": "Ketma-ket raqam ikkinchi",
                "assignee_ids": [str(actors["xodim"])],
            },
        )

        assert first.status_code == 201, first.text
        assert second.status_code == 201, second.text
        first_body = first.json()
        second_body = second.json()
        actors["tasks"].extend(
            [uuid.UUID(first_body["id"]), uuid.UUID(second_body["id"])]
        )
        assert isinstance(first_body["number"], int)
        assert second_body["number"] > first_body["number"]
    finally:
        await client.aclose()
        _release()


async def test_profile_default_source_roundtrip_and_clear(actors):
    """A user can choose a live source as their composer default and clear it."""
    source_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(TaskSource(id=source_id, name=f"Profil manbasi {source_id.hex[:6]}"))
        await db.commit()
    actors["sources"].append(source_id)

    client = await _client_for(actors["admin"])
    try:
        response = await client.patch(
            "/v1/users/me/profile",
            json={"default_task_source_id": str(source_id)},
        )
        assert response.status_code == 200, response.text
        assert response.json()["default_task_source_id"] == str(source_id)

        response = await client.patch(
            "/v1/users/me/profile",
            json={"default_task_source_id": None},
        )
        assert response.status_code == 200, response.text
        assert response.json()["default_task_source_id"] is None

        response = await client.patch(
            "/v1/users/me/profile",
            json={"default_task_source_id": str(uuid.uuid4())},
        )
        assert response.status_code == 400, response.text
    finally:
        await client.aclose()
        _release()


async def test_task_list_orders_newest_created_first(actors):
    older_id = uuid.uuid4()
    newer_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        db.add_all([
            Task(
                id=older_id,
                title="Oldin yaratilgan",
                creator_id=actors["admin"],
                status=TaskStatus.CREATED,
                created_at=now - timedelta(minutes=5),
            ),
            Task(
                id=newer_id,
                title="Keyin yaratilgan",
                creator_id=actors["admin"],
                status=TaskStatus.CREATED,
                created_at=now,
            ),
        ])
        await db.commit()
    actors["tasks"].extend([older_id, newer_id])

    client = await _client_for(actors["admin"])
    try:
        response = await client.get(
            "/v1/tasks",
            params={"creator_id": str(actors["admin"]), "page_size": 100},
        )
        assert response.status_code == 200, response.text
        ids = [item["id"] for item in response.json()["items"]]
        assert ids.index(str(newer_id)) < ids.index(str(older_id))
    finally:
        await client.aclose()
        _release()


async def test_task_list_paginates_after_delayed_mode_filter(actors):
    regular_ids = [uuid.uuid4() for _ in range(11)]
    delayed_pending_id = uuid.uuid4()
    delayed_done_id = uuid.uuid4()
    actors["tasks"].extend([*regular_ids, delayed_pending_id, delayed_done_id])

    async with AsyncSessionLocal() as db:
        db.add_all(
            [
                Task(
                    id=task_id,
                    title=f"Oddiy pagination {index}",
                    creator_id=actors["admin"],
                    status=TaskStatus.CREATED,
                )
                for index, task_id in enumerate(regular_ids)
            ]
            + [
                Task(
                    id=delayed_pending_id,
                    title="Kechikkan bajarilmagan",
                    creator_id=actors["admin"],
                    status=TaskStatus.ASSIGNED,
                ),
                Task(
                    id=delayed_done_id,
                    title="Kechikkan bajarilgan",
                    creator_id=actors["admin"],
                    status=TaskStatus.COMPLETED,
                ),
            ]
        )
        await db.flush()
        db.add_all(
            [
                TaskFlag(
                    task_id=delayed_pending_id,
                    flag_type=TaskFlagType.DELAYED,
                ),
                TaskFlag(
                    task_id=delayed_done_id,
                    flag_type=TaskFlagType.DELAYED,
                ),
            ]
        )
        await db.commit()

    client = await _client_for(actors["admin"])
    try:
        first = await client.get(
            "/v1/tasks",
            params={"delayed": "exclude", "page": 1, "page_size": 10},
        )
        second = await client.get(
            "/v1/tasks",
            params={"delayed": "exclude", "page": 2, "page_size": 10},
        )
        pending = await client.get(
            "/v1/tasks",
            params={"delayed": "pending", "page_size": 10},
        )
        done = await client.get(
            "/v1/tasks",
            params={"delayed": "done", "page_size": 10},
        )
        all_delayed = await client.get(
            "/v1/tasks",
            params={"delayed": "all", "page_size": 10},
        )

        assert first.status_code == 200, first.text
        assert first.json()["total"] == 11
        assert len(first.json()["items"]) == 10
        assert second.json()["total"] == 11
        assert len(second.json()["items"]) == 1
        assert [item["id"] for item in pending.json()["items"]] == [
            str(delayed_pending_id)
        ]
        assert [item["id"] for item in done.json()["items"]] == [
            str(delayed_done_id)
        ]
        assert all_delayed.json()["total"] == 2
        assert {item["id"] for item in all_delayed.json()["items"]} == {
            str(delayed_pending_id),
            str(delayed_done_id),
        }
    finally:
        await client.aclose()
        _release()


async def test_quick_text_and_file_create_task_with_source(actors, monkeypatch):
    """Quick send accepts non-audio content and persists its task attachments."""
    source_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(TaskSource(id=source_id, name=f"Tezkor manba {source_id.hex[:6]}"))
        await db.commit()
    actors["sources"].append(source_id)

    monkeypatch.setattr(tasks_api, "put_object", lambda *args, **kwargs: None)
    monkeypatch.setattr(tasks_api, "publish_task_created", AsyncMock(return_value=None))

    client = await _client_for(actors["admin"])
    try:
        response = await client.post(
            "/v1/tasks/quick-voice",
            data={
                "assignee_ids": str(actors["xodim"]),
                "text": "Tezkor yozma topshiriq",
                "source_id": str(source_id),
            },
            files=[("files", ("dalil.txt", b"tasdiq", "text/plain"))],
        )
        assert response.status_code == 202, response.text
        body = response.json()
        assert body["analysis_status"] == "not_required"
        task_id = uuid.UUID(body["id"])
        actors["tasks"].append(task_id)

        task_response = await client.get(f"/v1/tasks/{task_id}")
        assert task_response.status_code == 200, task_response.text
        assert task_response.json()["source_id"] == str(source_id)
        assert task_response.json()["description"] == "Tezkor yozma topshiriq"

        files_response = await client.get(f"/v1/tasks/{task_id}/files")
        assert files_response.status_code == 200, files_response.text
        assert [item["filename"] for item in files_response.json()] == ["dalil.txt"]
    finally:
        await client.aclose()
        _release()


async def test_quick_audio_rejects_tenth_attachment(actors):
    client = await _client_for(actors["admin"])
    try:
        response = await client.post(
            "/v1/tasks/quick-voice",
            data={"assignee_ids": str(actors["xodim"])},
            files=[
                ("file", ("voice.webm", b"voice", "audio/webm")),
                *[
                    ("files", (f"dalil-{index}.txt", b"x", "text/plain"))
                    for index in range(10)
                ],
            ],
        )

        assert response.status_code == 400, response.text
        assert response.json()["detail"] == "Ko'pi bilan 9 ta fayl biriktirish mumkin"
    finally:
        await client.aclose()
        _release()


async def test_task_files_are_hidden_outside_visible_scope(actors):
    task_id = uuid.uuid4()
    file_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            Task(
                id=task_id,
                title="Faqat yaratuvchiga ko'rinadi",
                creator_id=actors["admin"],
                status=TaskStatus.CREATED,
            )
        )
        await db.flush()
        db.add(
            TaskFile(
                id=file_id,
                task_id=task_id,
                user_id=actors["admin"],
                minio_key=f"tasks/{task_id}/{file_id}/maxfiy.txt",
                filename="maxfiy.txt",
                size_bytes=6,
                content_type="text/plain",
            )
        )
        await db.commit()
    actors["tasks"].append(task_id)

    client = await _client_for(actors["xodim"])
    try:
        detail = await client.get(f"/v1/tasks/{task_id}")
        assert detail.status_code == 404, detail.text

        listed = await client.get(f"/v1/tasks/{task_id}/files")
        assert listed.status_code == 404, listed.text

        downloaded = await client.get(f"/v1/tasks/{task_id}/files/{file_id}")
        assert downloaded.status_code == 404, downloaded.text
    finally:
        await client.aclose()
        _release()


async def test_quick_upload_cleans_partial_minio_writes(actors, monkeypatch):
    written: list[str] = []
    deleted: list[str] = []

    def fail_second_upload(key, *_args, **_kwargs):
        if written:
            raise RuntimeError("storage interrupted")
        written.append(key)

    monkeypatch.setattr(tasks_api, "put_object", fail_second_upload)
    monkeypatch.setattr(tasks_api, "delete_object", deleted.append)

    client = await _client_for(actors["admin"])
    try:
        with pytest.raises(RuntimeError, match="storage interrupted"):
            await client.post(
                "/v1/tasks/quick-voice",
                data={
                    "assignee_ids": str(actors["xodim"]),
                    "text": "Yarim upload rollback",
                },
                files=[
                    ("files", ("bir.txt", b"bir", "text/plain")),
                    ("files", ("ikki.txt", b"ikki", "text/plain")),
                ],
            )
        assert len(written) == 1
        assert deleted == written

        async with AsyncSessionLocal() as db:
            task = await db.scalar(
                select(Task).where(Task.title == "Yarim upload rollback")
            )
            assert task is None
    finally:
        await client.aclose()
        _release()


async def test_quick_audio_broker_failure_uses_notification_fallback(actors, monkeypatch):
    from app.celery.tasks import quick_voice_task
    from app.domains.assistant import service as assistant_service
    from app.domains.tasks import events as task_events
    from app.domains.telegram import keyboards, sender as telegram_sender
    from app.shared import storage

    def fail_enqueue(*_args, **_kwargs):
        raise RuntimeError("broker down")

    monkeypatch.setattr(tasks_api, "put_object", lambda *args, **kwargs: None)
    published = AsyncMock(side_effect=RuntimeError("kafka down"))
    monkeypatch.setattr(tasks_api, "publish_task_created", published)
    monkeypatch.setattr(
        quick_voice_task.process_quick_voice_task,
        "delay",
        fail_enqueue,
    )

    client = await _client_for(actors["admin"])
    try:
        response = await client.post(
            "/v1/tasks/quick-voice",
            data={
                "assignee_ids": str(actors["xodim"]),
                "text": "Audio yonidagi yozma izoh",
            },
            files=[("file", ("voice.webm", b"voice", "audio/webm"))],
        )
        assert response.status_code == 202, response.text
        body = response.json()
        assert body["analysis_status"] == "queue_failed"
        task_id = uuid.UUID(body["id"])
        actors["tasks"].append(task_id)
        published.assert_awaited_once()
        tasks_api.notifier.publish.assert_awaited()

        task_response = await client.get(f"/v1/tasks/{task_id}")
        assert "Audio yonidagi yozma izoh" in task_response.json()["description"]
        assert "quick_voice_delivery_fallback" in task_response.json()["tags"]
        assert "quick_voice_event_published" not in task_response.json()["tags"]

        # The event failure does not suppress the immediate fallback notifier.
        # If the ambiguous broker publish did reach a worker, that worker
        # repairs only the missing event and does not duplicate Telegram.
        async with AsyncSessionLocal() as db:
            audio_file_id = await db.scalar(
                select(TaskFile.id).where(TaskFile.task_id == task_id)
            )

        class AudioStream:
            def read(self):
                return b"voice"

            def close(self):
                return None

            def release_conn(self):
                return None

        repaired_event = AsyncMock(return_value=None)
        send_audio = AsyncMock(return_value={"sent": True, "message_id": 999})
        monkeypatch.setattr(task_events, "publish_task_created", repaired_event)
        monkeypatch.setattr(storage, "get_object_stream", lambda _key: AudioStream())
        monkeypatch.setattr(telegram_sender, "send_audio_to_user", send_audio)
        monkeypatch.setattr(keyboards, "build_task_keyboard", lambda _task: None)
        monkeypatch.setattr(
            assistant_service,
            "transcribe_audio",
            AsyncMock(return_value=""),
        )
        result = await quick_voice_task._process(
            str(task_id),
            str(audio_file_id),
            str(actors["admin"]),
            [str(actors["xodim"])],
            delivery_attempt="ambiguous-worker:0",
        )

        assert result["status"] == "audio_only"
        repaired_event.assert_awaited_once()
        send_audio.assert_not_awaited()
        tasks_api.notifier.publish.assert_awaited_once()
    finally:
        await client.aclose()
        _release()


async def test_quick_voice_worker_repairs_partial_fallback_fanout(actors, monkeypatch):
    from app.celery.tasks import quick_voice_task
    from app.domains.assistant import service as assistant_service
    from app.domains.tasks import events as task_events
    from app.domains.telegram import keyboards, sender as telegram_sender
    from app.shared import storage
    from app.shared.notifications import publisher

    second_id = uuid.uuid4()
    actors["extra_users"].append(second_id)
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=second_id,
                username=f"ts_xod_{second_id.hex[:6]}",
                email=f"ts_xod_{second_id.hex[:6]}@t.test",
                full_name="TS Ikkinchi xodim",
                hashed_password="x",
                role=Role.XODIM,
                score=0,
            )
        )
        await db.commit()

    monkeypatch.setattr(tasks_api, "put_object", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        tasks_api,
        "publish_task_created",
        AsyncMock(return_value=None),
    )

    def fail_enqueue(*_args, **_kwargs):
        raise RuntimeError("ambiguous broker failure")

    monkeypatch.setattr(
        quick_voice_task.process_quick_voice_task,
        "delay",
        fail_enqueue,
    )
    fallback_calls: list[uuid.UUID] = []

    async def partial_fallback(_db, _task, recipient_ids, _sender):
        uid = recipient_ids[0]
        fallback_calls.append(uid)
        if uid == second_id:
            raise RuntimeError("second recipient transport failed")

    monkeypatch.setattr(tasks_api, "_notify_task_assigned", partial_fallback)

    client = await _client_for(actors["admin"])
    try:
        response = await client.post(
            "/v1/tasks/quick-voice",
            data={
                "assignee_ids": [str(actors["xodim"]), str(second_id)],
            },
            files=[("file", ("voice.webm", b"voice", "audio/webm"))],
        )
        assert response.status_code == 202, response.text
        task_id = uuid.UUID(response.json()["id"])
        actors["tasks"].append(task_id)
        assert fallback_calls == [actors["xodim"], second_id]

        async with AsyncSessionLocal() as db:
            task = await db.get(Task, task_id)
            audio_file_id = await db.scalar(
                select(TaskFile.id).where(TaskFile.task_id == task_id)
            )
            markers = set(task.tags or [])
        assert f"quick_voice_audio:{actors['xodim']}" in markers
        assert f"quick_voice_audio:{second_id}" not in markers
        assert "quick_voice_delivery_fallback_complete" in markers

        class AudioStream:
            def read(self):
                return b"voice"

            def close(self):
                return None

            def release_conn(self):
                return None

        send_audio = AsyncMock(return_value={"sent": True, "message_id": 1001})
        repaired_notification = AsyncMock(return_value=None)
        monkeypatch.setattr(storage, "get_object_stream", lambda _key: AudioStream())
        monkeypatch.setattr(task_events, "publish_task_created", AsyncMock())
        monkeypatch.setattr(telegram_sender, "send_audio_to_user", send_audio)
        monkeypatch.setattr(publisher, "publish", repaired_notification)
        monkeypatch.setattr(keyboards, "build_task_keyboard", lambda _task: None)
        monkeypatch.setattr(
            assistant_service,
            "transcribe_audio",
            AsyncMock(return_value=""),
        )

        result = await quick_voice_task._process(
            str(task_id),
            str(audio_file_id),
            str(actors["admin"]),
            [str(actors["xodim"]), str(second_id)],
            delivery_attempt="partial-repair:0",
        )

        assert result["status"] == "audio_only"
        send_audio.assert_awaited_once()
        assert send_audio.await_args.kwargs["user_id"] == second_id
        repaired_notification.assert_awaited_once()
        assert repaired_notification.await_args.args[1].user_id == second_id
    finally:
        await client.aclose()
        _release()


async def test_duplicate_quick_voice_worker_attempt_delivers_only_once(actors, monkeypatch):
    """Concurrent redelivery of one Celery attempt cannot duplicate fan-out."""
    from app.celery.tasks import quick_voice_task
    from app.domains.assistant import service as assistant_service
    from app.domains.tasks import events as task_events
    from app.domains.telegram import keyboards, sender as telegram_sender
    from app.shared import storage
    from app.shared.notifications import publisher

    task_id = uuid.uuid4()
    file_id = uuid.uuid4()
    attachment_id = uuid.uuid4()
    actors["tasks"].append(task_id)
    async with AsyncSessionLocal() as db:
        db.add(
            Task(
                id=task_id,
                title="Takrorlanmaydigan audio",
                description="Ovoz tahlil qilinmoqda…",
                creator_id=actors["admin"],
                status=TaskStatus.ASSIGNED,
            )
        )
        db.add(
            TaskAssignee(
                task_id=task_id,
                user_id=actors["xodim"],
                is_responsible=True,
                status=TaskStatus.ASSIGNED,
            )
        )
        db.add(
            TaskFile(
                id=file_id,
                task_id=task_id,
                user_id=actors["admin"],
                minio_key=f"tasks/{task_id}/voice.webm",
                filename="voice.webm",
                size_bytes=5,
                content_type="audio/webm",
            )
        )
        db.add(
            TaskFile(
                id=attachment_id,
                task_id=task_id,
                user_id=actors["admin"],
                minio_key=f"tasks/{task_id}/evidence.jpg",
                filename="evidence.jpg",
                size_bytes=5,
                content_type="image/jpeg",
            )
        )
        await db.commit()

    class AudioStream:
        def read(self):
            return b"voice"

        def close(self):
            return None

        def release_conn(self):
            return None

    publish_event = AsyncMock(return_value=None)
    send_audio = AsyncMock(return_value={"sent": True, "message_id": 777})
    send_bundle = AsyncMock(
        return_value={
            "sent": True,
            "message_id": 777,
            "message_ids": [777, 778],
        }
    )
    send_attachment = AsyncMock(return_value={"sent": True, "message_id": 778})
    publish_notification = AsyncMock(return_value=None)
    monkeypatch.setattr(storage, "get_object_stream", lambda _key: AudioStream())
    monkeypatch.setattr(task_events, "publish_task_created", publish_event)
    monkeypatch.setattr(telegram_sender, "send_audio_to_user", send_audio)
    monkeypatch.setattr(
        telegram_sender,
        "send_audio_with_attachments_to_user",
        send_bundle,
    )
    monkeypatch.setattr(
        telegram_sender,
        "send_attachment_to_user",
        send_attachment,
    )
    monkeypatch.setattr(publisher, "publish", publish_notification)
    monkeypatch.setattr(keyboards, "build_task_keyboard", lambda _task: None)
    monkeypatch.setattr(
        assistant_service,
        "transcribe_audio",
        AsyncMock(return_value=""),
    )

    args = (
        str(task_id),
        str(file_id),
        str(actors["admin"]),
        [str(actors["xodim"])],
    )
    results = await asyncio.gather(
        quick_voice_task._process(*args, delivery_attempt="celery-id:0"),
        quick_voice_task._process(*args, delivery_attempt="celery-id:0"),
    )

    assert {result["status"] for result in results} == {"audio_only", "duplicate"}
    publish_event.assert_awaited_once()
    send_audio.assert_not_awaited()
    send_bundle.assert_awaited_once()
    assert send_bundle.await_args.kwargs["attachments"] == [
        (b"voice", "evidence.jpg", "image/jpeg")
    ]
    send_attachment.assert_not_awaited()
    publish_notification.assert_awaited_once()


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
