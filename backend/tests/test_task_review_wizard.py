"""Review wizard endpoint — samaradorlik-hpj.2 (EW-2).

Covers:
- POST /tasks/{id}/review persists estimate + acks + reviewed_at
- only the assignee may review their own assignment
- deadline-change request routes into the existing deadline_requests flow
- ack + request-change are mutually exclusive (422)
- impossible-plan (estimate upper bound >= remaining) warns immediately
- a comfortably-sized estimate does not warn
- the estimate is surfaced on task GET
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.deadline_requests.models import (
    DeadlineChangeRequest,
    DeadlineRequestStatus,
)
from app.domains.tasks.models import (
    EffortRange,
    Task,
    TaskAssignee,
    TaskFlag,
    TaskStatus,
)
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _silence_kafka(monkeypatch):
    """The wizard publishes notifications — stub Kafka/FCM so the tests do
    not need a broker. Same pattern as test_escalation_engine."""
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
    exec_id = uuid.uuid4()
    other_id = uuid.uuid4()
    dept_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        from app.domains.departments.models import Department

        db.add(Department(id=dept_id, name=f"rw_dept_{dept_id.hex[:6]}"))
        db.add_all([
            User(
                id=creator_id,
                username=f"rw_c_{creator_id.hex[:6]}",
                email=f"rw_c_{creator_id.hex[:6]}@t.test",
                full_name="RwCreator",
                hashed_password="x",
                role=Role.RAHBAR,
                department_id=dept_id,
                score=0,
                is_active=True,
            ),
            User(
                id=exec_id,
                username=f"rw_e_{exec_id.hex[:6]}",
                email=f"rw_e_{exec_id.hex[:6]}@t.test",
                full_name="RwExec",
                hashed_password="x",
                role=Role.XODIM,
                department_id=dept_id,
                score=0,
                is_active=True,
            ),
            User(
                id=other_id,
                username=f"rw_o_{other_id.hex[:6]}",
                email=f"rw_o_{other_id.hex[:6]}@t.test",
                full_name="RwOther",
                hashed_password="x",
                role=Role.XODIM,
                department_id=dept_id,
                score=0,
                is_active=True,
            ),
        ])
        await db.commit()

    yield {
        "creator": creator_id,
        "exec": exec_id,
        "other": other_id,
        "dept": dept_id,
    }

    async with AsyncSessionLocal() as db:
        from app.domains.departments.models import Department
        from app.domains.notifications.models import Notification

        uids = [creator_id, exec_id, other_id]
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(uids)))
        await db.execute(
            delete(Notification).where(Notification.user_id.in_(uids))
        )
        rows = await db.execute(
            select(Task.id).where(Task.creator_id == creator_id)
        )
        for (tid,) in rows.all():
            await db.execute(
                delete(DeadlineChangeRequest).where(
                    DeadlineChangeRequest.task_id == tid
                )
            )
            await db.execute(delete(TaskFlag).where(TaskFlag.task_id == tid))
            await db.execute(
                delete(TaskAssignee).where(TaskAssignee.task_id == tid)
            )
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(uids)))
        await db.execute(delete(Department).where(Department.id == dept_id))
        await db.commit()


async def _make_task(
    actors,
    *,
    deadline_in_hours: float | None = 168,
    status: TaskStatus = TaskStatus.ASSIGNED,
) -> uuid.UUID:
    task_id = uuid.uuid4()
    deadline = (
        datetime.now(timezone.utc) + timedelta(hours=deadline_in_hours)
        if deadline_in_hours is not None
        else None
    )
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id,
            title="rw-task",
            creator_id=actors["creator"],
            department_id=actors["dept"],
            deadline=deadline,
            status=status,
        ))
        await db.flush()
        db.add(TaskAssignee(
            task_id=task_id,
            user_id=actors["exec"],
            is_responsible=True,
            status=TaskStatus.ASSIGNED,
        ))
        await db.commit()
    return task_id


def _client(as_user_id: uuid.UUID):
    async def _override():
        async with AsyncSessionLocal() as db:
            return await db.get(User, as_user_id)

    app.dependency_overrides[get_current_user] = _override
    return AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    )


async def _assignee(task_id: uuid.UUID, user_id: uuid.UUID) -> TaskAssignee:
    async with AsyncSessionLocal() as db:
        row = await db.execute(
            select(TaskAssignee).where(
                TaskAssignee.task_id == task_id,
                TaskAssignee.user_id == user_id,
            )
        )
        return row.scalar_one()


async def test_review_persists_estimate_and_acks(actors):
    task_id = await _make_task(actors)
    try:
        async with _client(actors["exec"]) as c:
            r = await c.post(
                f"/v1/tasks/{task_id}/review",
                json={
                    "estimate": "2-3 days",
                    "priority_ack": True,
                    "deadline_ack": True,
                },
            )
        assert r.status_code == 200, r.text
        payload = r.json()
        assert payload["effort_estimate"] == "2-3 days"
        assert payload["priority_ack"] is True
        assert payload["deadline_ack"] is True
        assert payload["deadline_request_id"] is None
        # 7d deadline vs 3d upper bound → still fits.
        assert payload["estimate_exceeds_deadline"] is False

        a = await _assignee(task_id, actors["exec"])
        assert a.effort_estimate == EffortRange.D2_3
        assert a.reviewed_at is not None
        assert a.priority_ack is True
        assert a.deadline_ack is True
    finally:
        app.dependency_overrides.clear()


async def test_review_rejected_for_non_assignee(actors):
    task_id = await _make_task(actors)
    try:
        # The creator is not an assignee — the estimate is the executor's own.
        async with _client(actors["creator"]) as c:
            r = await c.post(
                f"/v1/tasks/{task_id}/review",
                json={"estimate": "1 day", "priority_ack": True},
            )
        assert r.status_code == 403, r.text

        a = await _assignee(task_id, actors["exec"])
        assert a.reviewed_at is None
        assert a.effort_estimate is None
    finally:
        app.dependency_overrides.clear()


async def test_review_routes_deadline_change_request(actors):
    task_id = await _make_task(actors)
    new_deadline = datetime.now(timezone.utc) + timedelta(days=21)
    try:
        async with _client(actors["exec"]) as c:
            r = await c.post(
                f"/v1/tasks/{task_id}/review",
                json={
                    "estimate": "4-7 days",
                    "priority_ack": True,
                    "deadline_ack": False,
                    "requested_deadline": new_deadline.isoformat(),
                    "deadline_reason": "Kutilganidan ko'proq vaqt kerak",
                },
            )
        assert r.status_code == 200, r.text
        req_id = r.json()["deadline_request_id"]
        assert req_id is not None

        async with AsyncSessionLocal() as db:
            req = await db.get(DeadlineChangeRequest, uuid.UUID(req_id))
            assert req is not None
            assert req.task_id == task_id
            assert req.proposer_id == actors["exec"]
            assert req.status == DeadlineRequestStatus.PENDING

            # The task deadline itself must NOT move until approval.
            task = await db.get(Task, task_id)
            assert task.deadline < new_deadline
            assert task.proposed_deadline is not None

        # The wizard is still recorded as completed.
        a = await _assignee(task_id, actors["exec"])
        assert a.reviewed_at is not None
        assert a.deadline_ack is False
    finally:
        app.dependency_overrides.clear()


async def test_ack_and_request_change_are_mutually_exclusive(actors):
    task_id = await _make_task(actors)
    try:
        async with _client(actors["exec"]) as c:
            r = await c.post(
                f"/v1/tasks/{task_id}/review",
                json={
                    "estimate": "1 day",
                    "deadline_ack": True,
                    "requested_deadline": (
                        datetime.now(timezone.utc) + timedelta(days=9)
                    ).isoformat(),
                    "deadline_reason": "boshqa sana",
                },
            )
        assert r.status_code == 422, r.text
    finally:
        app.dependency_overrides.clear()


async def test_impossible_plan_warns_immediately(actors):
    # 12h left, estimate upper bound 24h → cannot fit.
    task_id = await _make_task(actors, deadline_in_hours=12)
    try:
        async with _client(actors["exec"]) as c:
            r = await c.post(
                f"/v1/tasks/{task_id}/review",
                json={
                    "estimate": "1 day",
                    "priority_ack": True,
                    "deadline_ack": True,
                },
            )
        assert r.status_code == 200, r.text
        assert r.json()["estimate_exceeds_deadline"] is True

        async with AsyncSessionLocal() as db:
            from app.domains.notifications.models import (
                Notification,
                NotificationType,
            )

            rows = await db.execute(
                select(Notification).where(
                    Notification.user_id == actors["exec"],
                    Notification.type
                    == NotificationType.TASK_ESTIMATE_EXCEEDS_DEADLINE,
                )
            )
            assert rows.scalars().first() is not None
    finally:
        app.dependency_overrides.clear()


async def test_no_deadline_never_flags_impossible(actors):
    task_id = await _make_task(actors, deadline_in_hours=None)
    try:
        async with _client(actors["exec"]) as c:
            r = await c.post(
                f"/v1/tasks/{task_id}/review",
                json={"estimate": ">1 week", "priority_ack": True},
            )
        assert r.status_code == 200, r.text
        # No deadline → nothing to compare against, so no warning.
        assert r.json()["estimate_exceeds_deadline"] is False
    finally:
        app.dependency_overrides.clear()


async def test_estimate_surfaced_on_task_get(actors):
    task_id = await _make_task(actors)
    try:
        async with _client(actors["exec"]) as c:
            await c.post(
                f"/v1/tasks/{task_id}/review",
                json={
                    "estimate": "1-4h",
                    "priority_ack": True,
                    "deadline_ack": True,
                },
            )
            g = await c.get(f"/v1/tasks/{task_id}")
        assert g.status_code == 200, g.text
        me = next(
            a for a in g.json()["assignees"]
            if a["user_id"] == str(actors["exec"])
        )
        assert me["effort_estimate"] == "1-4h"
        assert me["reviewed_at"] is not None
        assert me["priority_ack"] is True
        assert me["deadline_ack"] is True
    finally:
        app.dependency_overrides.clear()
