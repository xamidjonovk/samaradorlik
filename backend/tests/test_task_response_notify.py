"""Executor work-submission → creator-chain notification fan-out (projects-xldl).

Covers POST /tasks/{id}/responses:
- one NotificationEvent per distinct ancestor creator
- response author is excluded from the recipient set
- TASK_RESPONSE_CREATED Kafka publish carries the root creator + root task id
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401  — register all ORM mappings
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.notifications.models import Notification, NotificationSendLog
from app.domains.taskflow.models import TaskFlowRule
from app.domains.tasks import api as tasks_api
from app.domains.tasks.models import (
    Task,
    TaskApproval,
    TaskAssignee,
    TaskResponse,
    TaskStatus,
)
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def actors():
    """Hokim, boshlik, xodim1, xodim2 for creator-chain notification tests.

    Task-flow policy is default-deny (see app/domains/taskflow/service.py):
    an assigner needs an enabled TaskFlowRule matching their role to assign
    anyone. The live dev DB seeds one rule ("Hokim": scope_role=RAHBAR,
    min_level=max_level=2, allow_cross_dept=True). All four fixture users are
    pinned to level=2 so:
      - hokim (RAHBAR) can assign boshlik or xodim1 directly under the
        existing Hokim rule (no new RAHBAR rule needed/added).
      - boshlik (BOLIM_BOSHLIGHI) needs its own rule to assign xodim1.
      - xodim1 (XODIM) needs its own rule to assign xodim2.
    Both new rules are scoped to their role only (never a NULL/wildcard
    scope_role) and torn down by id so they can't leak into other files'
    scenarios or the shared Hokim rule.
    """
    hokim_id = uuid.uuid4()
    boshlik_id = uuid.uuid4()
    xodim1_id = uuid.uuid4()
    xodim2_id = uuid.uuid4()
    rule_ids: list[uuid.UUID] = []
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"rh_{hokim_id.hex[:6]}", id=hokim_id,
                 email=f"rh_{hokim_id.hex[:6]}@t.test", full_name="Hokim",
                 hashed_password="x", role=Role.RAHBAR, level=2, score=100, is_active=True),
            User(username=f"rb_{boshlik_id.hex[:6]}", id=boshlik_id,
                 email=f"rb_{boshlik_id.hex[:6]}@t.test", full_name="Boshlik",
                 hashed_password="x", role=Role.BOLIM_BOSHLIGHI, level=2, score=100, is_active=True),
            User(username=f"rx1_{xodim1_id.hex[:6]}", id=xodim1_id,
                 email=f"rx1_{xodim1_id.hex[:6]}@t.test", full_name="Xodim1",
                 hashed_password="x", role=Role.XODIM, level=2, score=50, is_active=True),
            User(username=f"rx2_{xodim2_id.hex[:6]}", id=xodim2_id,
                 email=f"rx2_{xodim2_id.hex[:6]}@t.test", full_name="Xodim2",
                 hashed_password="x", role=Role.XODIM, level=2, score=50, is_active=True),
        ])
        boshlik_rule = TaskFlowRule(
            name="test-response-notify-boshlik-to-xodim",
            scope_role=Role.BOLIM_BOSHLIGHI,
            scope_department_id=None,
            min_level=2, max_level=2,
            allow_cross_dept=True,
            allow_assign_creator=False,
            enabled=True,
            priority=1,
        )
        xodim_rule = TaskFlowRule(
            name="test-response-notify-xodim-to-xodim",
            scope_role=Role.XODIM,
            scope_department_id=None,
            min_level=2, max_level=2,
            allow_cross_dept=True,
            allow_assign_creator=False,
            enabled=True,
            priority=1,
        )
        db.add_all([boshlik_rule, xodim_rule])
        await db.commit()
        rule_ids = [boshlik_rule.id, xodim_rule.id]
    yield {
        "hokim": hokim_id,
        "boshlik": boshlik_id,
        "xodim1": xodim1_id,
        "xodim2": xodim2_id,
    }
    async with AsyncSessionLocal() as db:
        ids = [hokim_id, boshlik_id, xodim1_id, xodim2_id]
        await db.execute(delete(NotificationSendLog).where(
            NotificationSendLog.recipient_user_id.in_(ids)
        ))
        await db.execute(delete(Notification).where(Notification.user_id.in_(ids)))
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(ids)))
        rows = await db.execute(select(Task.id).where(Task.creator_id.in_(ids)))
        for (tid,) in rows.all():
            await db.execute(delete(TaskApproval).where(TaskApproval.task_id == tid))
            await db.execute(delete(TaskResponse).where(TaskResponse.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
        await db.execute(delete(Task).where(Task.creator_id.in_(ids)))
        await db.execute(delete(User).where(User.id.in_(ids)))
        await db.execute(delete(TaskFlowRule).where(TaskFlowRule.id.in_(rule_ids)))
        await db.commit()


@pytest.fixture
def captured(monkeypatch):
    """Capture notifier events + the Kafka response-created publish."""
    events: list = []
    kafka_calls: list[dict] = []

    async def _capture_event(db, event):  # noqa: ARG001
        events.append(event)

    async def _capture_kafka(**kw):
        kafka_calls.append(kw)

    monkeypatch.setattr(tasks_api.notifier, "publish",
                        AsyncMock(side_effect=_capture_event))
    monkeypatch.setattr(tasks_api, "publish_task_response_created",
                        AsyncMock(side_effect=_capture_kafka))
    return {"events": events, "kafka": kafka_calls}


async def _client_for(user_id: uuid.UUID) -> AsyncClient:
    async with AsyncSessionLocal() as db:
        user = await db.get(User, user_id)
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _push_status(client: AsyncClient, tid: str, status: str) -> None:
    r = await client.post(f"/v1/tasks/{tid}/status", json={"status": status})
    assert r.status_code == 200, r.text


async def _create_task(client: AsyncClient, **kw) -> dict:
    r = await client.post("/v1/tasks", json=kw)
    assert r.status_code == 201, r.text
    return r.json()


async def _build_chain(actors) -> dict:
    """A(hokim→boshlik) → B(boshlik→xodim1) → C(xodim1→xodim2)."""
    deadline = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    hokim = await _client_for(actors["hokim"])
    try:
        a = await _create_task(
            hokim, title="alpha",
            assignee_ids=[str(actors["boshlik"])], deadline=deadline,
        )
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    boshlik = await _client_for(actors["boshlik"])
    try:
        await _push_status(boshlik, a["id"], "in_progress")
        b = await _create_task(
            boshlik, title="beta", assignee_ids=[str(actors["xodim1"])],
            parent_task_id=a["id"],
            deadline=(datetime.now(timezone.utc) + timedelta(days=8)).isoformat(),
        )
    finally:
        await boshlik.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    x1 = await _client_for(actors["xodim1"])
    try:
        await _push_status(x1, b["id"], "in_progress")
        c = await _create_task(
            x1, title="gamma", assignee_ids=[str(actors["xodim2"])],
            parent_task_id=b["id"],
            deadline=(datetime.now(timezone.utc) + timedelta(days=6)).isoformat(),
        )
    finally:
        await x1.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    return {"a": a["id"], "b": b["id"], "c": c["id"]}


async def _submit_response(uid: uuid.UUID, tid: str, comment: str) -> dict:
    client = await _client_for(uid)
    try:
        async with AsyncSessionLocal() as db:
            t = await db.get(Task, uuid.UUID(tid))
            if t.status != TaskStatus.IN_PROGRESS:
                await _push_status(client, tid, "in_progress")
        r = await client.post(
            f"/v1/tasks/{tid}/responses",
            json={"comment": comment, "attachment_ids": []},
        )
        assert r.status_code == 201, r.text
        return r.json()
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_response_notifies_full_creator_chain(actors, captured):
    """xodim2 submits on C; chain creators (xodim1, boshlik, hokim) all
    receive a TASK_RESPONSE_CREATED notification — author is not notified."""
    ids = await _build_chain(actors)
    captured["events"].clear()
    captured["kafka"].clear()

    response = await _submit_response(actors["xodim2"], ids["c"], "C-javob")

    recipients = {ev.user_id for ev in captured["events"]}
    assert recipients == {actors["xodim1"], actors["boshlik"], actors["hokim"]}
    assert actors["xodim2"] not in recipients  # author excluded

    for ev in captured["events"]:
        assert ev.event_type == "task.response_created"
        assert ev.notif_type == "task_response_created"
        assert ev.data["task_id"] == ids["c"]
        assert ev.data["response_id"] == response["id"]
        assert ev.data["root_task_id"] == ids["a"]
        assert ev.sender_id == actors["xodim2"]


async def test_response_on_root_notifies_only_root_creator_when_solo(actors, captured):
    """Single-level task: assignee submits, only the task creator is notified."""
    deadline = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
    hokim = await _client_for(actors["hokim"])
    try:
        a = await _create_task(
            hokim, title="solo",
            assignee_ids=[str(actors["xodim1"])], deadline=deadline,
        )
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    captured["events"].clear()
    captured["kafka"].clear()

    await _submit_response(actors["xodim1"], a["id"], "done")

    assert [ev.user_id for ev in captured["events"]] == [actors["hokim"]]
    assert len(captured["kafka"]) == 1
    kw = captured["kafka"][0]
    assert kw["task_id"] == a["id"]
    assert kw["root_task_id"] == a["id"]
    assert kw["root_creator_id"] == str(actors["hokim"])
    assert kw["author_id"] == str(actors["xodim1"])


async def test_response_persists_in_app_notification_rows(actors, monkeypatch):
    """End-to-end through the real notifier handler: in-app Notification rows
    are created for each chain creator, with stable type+data payload."""
    # Stub only the FCM enqueue + Kafka edges, leave notifier handler real.
    monkeypatch.setattr(
        "app.domains.notifications.consumer.enqueue_push",
        lambda **kw: None,
    )
    monkeypatch.setattr(
        "app.domains.notifications.consumer.kafka_publish_notification",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        tasks_api, "publish_task_response_created", AsyncMock(return_value=None)
    )

    ids = await _build_chain(actors)
    response = await _submit_response(actors["xodim2"], ids["c"], "deep submit")

    chain_creator_ids = [actors["xodim1"], actors["boshlik"], actors["hokim"]]
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(
            select(Notification).where(
                Notification.user_id.in_(chain_creator_ids),
                Notification.data["response_id"].astext == response["id"],
            )
        )).scalars().all()

    by_user = {r.user_id: r for r in rows}
    assert set(by_user.keys()) == set(chain_creator_ids)
    for r in rows:
        assert r.type.value == "task_response_created"
        assert r.data["task_id"] == ids["c"]
        assert r.data["root_task_id"] == ids["a"]
