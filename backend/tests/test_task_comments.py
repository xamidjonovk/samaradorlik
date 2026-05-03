"""Free-form task comment thread between executors and creator chain
(projects-2jnn.1, projects-2jnn.2).

Append-only by design — covers POST + GET. Edit/delete intentionally
omitted in v1 (audit trail). Notification fan-out covered too: one
in-app/push per distinct participant, author excluded.
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.domains.auth.deps import get_current_user
from app.domains.tasks import api as tasks_api
from app.domains.tasks.models import (
    Task,
    TaskAssignee,
    TaskComment,
    TaskStatus,
)
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def captured_notify(monkeypatch):
    events: list = []
    kafka: list[dict] = []

    async def _capture_event(db, event):  # noqa: ARG001
        events.append(event)

    async def _capture_kafka(**kw):
        kafka.append(kw)

    monkeypatch.setattr(tasks_api.notifier, "publish",
                        AsyncMock(side_effect=_capture_event))
    monkeypatch.setattr(tasks_api, "publish_task_comment_created",
                        AsyncMock(side_effect=_capture_kafka))
    return {"events": events, "kafka": kafka}


@pytest.fixture
async def comment_actors():
    creator_id = uuid.uuid4()
    executor_id = uuid.uuid4()
    stranger_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"cc_{creator_id.hex[:6]}", id=creator_id,
                 email=f"cc_{creator_id.hex[:6]}@t.test", full_name="Creator",
                 hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
            User(username=f"ce_{executor_id.hex[:6]}", id=executor_id,
                 email=f"ce_{executor_id.hex[:6]}@t.test", full_name="Executor",
                 hashed_password="x", role=Role.XODIM, score=0, is_active=True),
            User(username=f"cs_{stranger_id.hex[:6]}", id=stranger_id,
                 email=f"cs_{stranger_id.hex[:6]}@t.test", full_name="Stranger",
                 hashed_password="x", role=Role.XODIM, score=0, is_active=True),
        ])
        await db.commit()
    yield {"creator": creator_id, "executor": executor_id, "stranger": stranger_id}
    async with AsyncSessionLocal() as db:
        all_uids = [creator_id, executor_id, stranger_id]
        rows = await db.execute(select(Task.id).where(Task.creator_id == creator_id))
        for (tid,) in rows.all():
            await db.execute(delete(TaskComment).where(TaskComment.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(all_uids)))
        await db.commit()


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _get(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def _make_task(creator_id: uuid.UUID, assignee_id: uuid.UUID) -> uuid.UUID:
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="comment thread target",
            creator_id=creator_id, status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id, user_id=assignee_id, status=TaskStatus.IN_PROGRESS))
        await db.commit()
    return task_id


async def test_executor_can_post_comment(comment_actors):
    task_id = await _make_task(comment_actors["creator"], comment_actors["executor"])
    executor = await _get(comment_actors["executor"])
    async with await _client_for(executor) as client:
        r = await client.post(
            f"/v1/tasks/{task_id}/comments",
            json={"content": "Working on the report."},
        )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["content"] == "Working on the report."
    assert body["user_id"] == str(comment_actors["executor"])
    assert body["author"] == {
        "id": str(comment_actors["executor"]),
        "full_name": "Executor",
    }


async def test_creator_can_post_comment(comment_actors):
    task_id = await _make_task(comment_actors["creator"], comment_actors["executor"])
    creator = await _get(comment_actors["creator"])
    async with await _client_for(creator) as client:
        r = await client.post(
            f"/v1/tasks/{task_id}/comments",
            json={"content": "Status update?"},
        )
    assert r.status_code == 201, r.text


async def test_stranger_blocked_from_posting(comment_actors):
    task_id = await _make_task(comment_actors["creator"], comment_actors["executor"])
    stranger = await _get(comment_actors["stranger"])
    async with await _client_for(stranger) as client:
        r = await client.post(
            f"/v1/tasks/{task_id}/comments",
            json={"content": "I shouldn't be here."},
        )
    assert r.status_code == 403


async def test_stranger_blocked_from_listing(comment_actors):
    task_id = await _make_task(comment_actors["creator"], comment_actors["executor"])
    stranger = await _get(comment_actors["stranger"])
    async with await _client_for(stranger) as client:
        r = await client.get(f"/v1/tasks/{task_id}/comments")
    assert r.status_code == 403


async def test_list_returns_comments_in_order(comment_actors):
    task_id = await _make_task(comment_actors["creator"], comment_actors["executor"])
    creator = await _get(comment_actors["creator"])
    executor = await _get(comment_actors["executor"])

    async with await _client_for(executor) as client:
        r1 = await client.post(f"/v1/tasks/{task_id}/comments", json={"content": "first"})
        assert r1.status_code == 201, r1.text

    async with await _client_for(creator) as client:
        r2 = await client.post(f"/v1/tasks/{task_id}/comments", json={"content": "second"})
        assert r2.status_code == 201, r2.text
        r = await client.get(f"/v1/tasks/{task_id}/comments")

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 2
    assert body["page"] == 1
    assert body["page_size"] == 20
    contents = [c["content"] for c in body["data"]]
    assert contents == ["first", "second"]


async def test_list_pagination(comment_actors):
    task_id = await _make_task(comment_actors["creator"], comment_actors["executor"])
    executor = await _get(comment_actors["executor"])
    async with await _client_for(executor) as client:
        for i in range(5):
            r = await client.post(f"/v1/tasks/{task_id}/comments", json={"content": f"c{i}"})
            assert r.status_code == 201, r.text
        r = await client.get(f"/v1/tasks/{task_id}/comments?page=2&page_size=2")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 5
    assert body["page"] == 2
    assert body["page_size"] == 2
    assert [c["content"] for c in body["data"]] == ["c2", "c3"]


async def test_empty_content_rejected(comment_actors):
    task_id = await _make_task(comment_actors["creator"], comment_actors["executor"])
    executor = await _get(comment_actors["executor"])
    async with await _client_for(executor) as client:
        r = await client.post(f"/v1/tasks/{task_id}/comments", json={"content": ""})
    assert r.status_code == 422


async def test_missing_task_returns_404(comment_actors):
    executor = await _get(comment_actors["executor"])
    async with await _client_for(executor) as client:
        r = await client.get(f"/v1/tasks/{uuid.uuid4()}/comments")
    assert r.status_code == 404


# projects-2jnn.2 — notification fan-out

async def test_executor_comment_notifies_creator_only(comment_actors, captured_notify):
    task_id = await _make_task(comment_actors["creator"], comment_actors["executor"])
    executor = await _get(comment_actors["executor"])
    async with await _client_for(executor) as client:
        r = await client.post(f"/v1/tasks/{task_id}/comments", json={"content": "ping"})
    assert r.status_code == 201, r.text
    events = captured_notify["events"]
    assert len(events) == 1
    ev = events[0]
    assert ev.user_id == comment_actors["creator"]
    assert ev.notif_type == "new_comment"
    assert ev.event_type == "task.comment_created"
    assert ev.sender_id == comment_actors["executor"]
    assert ev.data["task_id"] == str(task_id)
    assert "comment_id" in ev.data
    assert ev.body == "ping"
    kafka = captured_notify["kafka"]
    assert len(kafka) == 1
    assert kafka[0]["task_id"] == str(task_id)
    assert kafka[0]["author_id"] == str(comment_actors["executor"])
    assert kafka[0]["creator_id"] == str(comment_actors["creator"])


async def test_creator_comment_notifies_executor(comment_actors, captured_notify):
    task_id = await _make_task(comment_actors["creator"], comment_actors["executor"])
    creator = await _get(comment_actors["creator"])
    async with await _client_for(creator) as client:
        r = await client.post(f"/v1/tasks/{task_id}/comments", json={"content": "status?"})
    assert r.status_code == 201, r.text
    events = captured_notify["events"]
    assert len(events) == 1
    assert events[0].user_id == comment_actors["executor"]
    assert events[0].sender_id == comment_actors["creator"]


async def test_author_excluded_from_recipients(comment_actors, captured_notify):
    """Creator who is also an assignee on their own task gets exactly one
    notification when the executor comments — and zero when they comment
    themselves."""
    task_id = await _make_task(comment_actors["creator"], comment_actors["executor"])
    # Add the creator as an assignee too — duplicate-safety check.
    async with AsyncSessionLocal() as db:
        db.add(TaskAssignee(
            task_id=task_id,
            user_id=comment_actors["creator"],
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.commit()

    creator = await _get(comment_actors["creator"])
    async with await _client_for(creator) as client:
        r = await client.post(f"/v1/tasks/{task_id}/comments", json={"content": "self"})
    assert r.status_code == 201, r.text
    # Only the executor should be notified — author excluded even though
    # they're both creator AND assignee.
    events = captured_notify["events"]
    assert len(events) == 1
    assert events[0].user_id == comment_actors["executor"]


async def test_prior_commenter_added_to_recipients(comment_actors, captured_notify):
    """Stranger isn't a creator/assignee, but once they've commented
    (admin-injected here) they should be looped in on the next comment."""
    task_id = await _make_task(comment_actors["creator"], comment_actors["executor"])
    # Inject a prior comment from "stranger" directly (bypass authz).
    async with AsyncSessionLocal() as db:
        db.add(TaskComment(
            task_id=task_id,
            user_id=comment_actors["stranger"],
            content="legacy",
        ))
        await db.commit()

    executor = await _get(comment_actors["executor"])
    async with await _client_for(executor) as client:
        r = await client.post(f"/v1/tasks/{task_id}/comments", json={"content": "next"})
    assert r.status_code == 201, r.text
    recipients = {e.user_id for e in captured_notify["events"]}
    assert recipients == {comment_actors["creator"], comment_actors["stranger"]}
