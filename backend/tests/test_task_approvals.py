"""Creator-chain approval flow (projects-rl1p / TASK_FLOW.md §9, post-rewrite).

The chain is now a single L0 row: approver_id = task.creator_id. Approve at L0
auto-completes the task. Reject still snapshots a STALE round and reverts to
IN_PROGRESS so a fresh round can start on the next IN_REVIEW transition.
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.notifications.models import Notification, NotificationSendLog
from app.domains.tasks import api as tasks_api
from app.domains.tasks import approvals as approval_svc
from app.domains.tasks.models import (
    Task,
    TaskApproval,
    TaskApprovalDecision,
    TaskAssignee,
    TaskStatus,
)
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def chain_actors():
    creator_id = uuid.uuid4()
    executor_id = uuid.uuid4()
    other_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"c_{creator_id.hex[:6]}", id=creator_id, email=f"c_{creator_id.hex[:6]}@t.test",
                 full_name="Creator", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
            User(username=f"e_{executor_id.hex[:6]}", id=executor_id, email=f"e_{executor_id.hex[:6]}@t.test",
                 full_name="Executor", hashed_password="x", role=Role.XODIM, score=0, is_active=True),
            User(username=f"o_{other_id.hex[:6]}", id=other_id, email=f"o_{other_id.hex[:6]}@t.test",
                 full_name="Other", hashed_password="x", role=Role.XODIM, score=0, is_active=True),
        ])
        await db.commit()
    yield {
        "creator": creator_id,
        "executor": executor_id,
        "other": other_id,
    }
    async with AsyncSessionLocal() as db:
        all_uids = [creator_id, executor_id, other_id]
        await db.execute(delete(NotificationSendLog).where(
            NotificationSendLog.recipient_user_id.in_(all_uids)
        ))
        await db.execute(delete(Notification).where(Notification.user_id.in_(all_uids)))
        await db.execute(delete(AuditLog).where(AuditLog.user_id.in_(all_uids)))
        rows = await db.execute(select(Task.id).where(Task.creator_id == creator_id))
        for (tid,) in rows.all():
            await db.execute(delete(TaskApproval).where(TaskApproval.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_(all_uids)))
        await db.commit()


@pytest.fixture
def captured(monkeypatch):
    """Stub out push fan-out so test environment doesn't talk to FCM."""
    pushes: list[dict] = []

    async def _capture(db, payload):  # noqa: ARG001
        pushes.append(payload)

    monkeypatch.setattr(tasks_api.notifier, "publish", AsyncMock(side_effect=_capture))
    return pushes


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _make_review_task(creator_id, executor_id) -> uuid.UUID:
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="approval target",
            creator_id=creator_id,
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id, user_id=executor_id, status=TaskStatus.IN_PROGRESS))
        await db.commit()
        task = await db.get(Task, task_id)
        task.status = TaskStatus.IN_REVIEW
        await approval_svc.start_approval_round(db, task)
        await db.commit()
    return task_id


async def _get(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def test_chain_is_creator_only(chain_actors, captured):
    """Single L0 row, approver_id = creator_id."""
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"]
    )
    async with AsyncSessionLocal() as db:
        rows = await approval_svc.get_active_round(db, task_id)
    assert len(rows) == 1
    assert rows[0].level == 0
    assert rows[0].round == 1
    assert rows[0].approver_id == chain_actors["creator"]
    assert rows[0].decision == TaskApprovalDecision.PENDING


async def test_creator_approve_auto_completes(chain_actors, captured):
    """Creator approve → chain done → task auto-flips to COMPLETED."""
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"]
    )
    creator = await _get(chain_actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/approve", json={"reason": "OK"},
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        t = await db.get(Task, task_id)
        assert t.status == TaskStatus.COMPLETED
        assert t.completed_at is not None
        assert await approval_svc.is_chain_fully_approved(db, task_id) is True


async def test_non_creator_blocked_from_approving(chain_actors, captured):
    """Only the task creator can approve."""
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"]
    )
    other = await _get(chain_actors["other"])
    client = await _client_for(other)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/approve", json={})
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_executor_blocked_from_approving(chain_actors, captured):
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"]
    )
    executor = await _get(chain_actors["executor"])
    client = await _client_for(executor)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/approve", json={})
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_creator_reject_reverts_to_in_progress(chain_actors, captured):
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"]
    )
    creator = await _get(chain_actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/reject",
            json={"reason": "yetarli emas"},
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        t = await db.get(Task, task_id)
        assert t.status == TaskStatus.IN_PROGRESS
        rows = await approval_svc.get_active_round(db, task_id)
        assert len(rows) == 1
        assert rows[0].decision == TaskApprovalDecision.REJECTED


async def test_last_rejection_surfaced_on_task_detail_after_reject(
    chain_actors, captured,
):
    """projects-l350: rejection reason persists on TaskOut.last_rejection
    even after the task drops back to IN_PROGRESS, so creator + every
    assignee in the delegation chain can read it without polling /approvals.
    Visible on both single GET and the bulk list endpoint."""
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"],
    )
    creator = await _get(chain_actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/reject",
            json={"reason": "yana ishlash kerak"},
        )
        assert r.status_code == 200, r.text
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    # Executor (assignee) reads the task and sees the rejection reason.
    executor = await _get(chain_actors["executor"])
    client = await _client_for(executor)
    try:
        detail = await client.get(f"/v1/tasks/{task_id}")
        assert detail.status_code == 200, detail.text
        body = detail.json()
        assert body["status"] == "in_progress"
        rej = body["last_rejection"]
        assert rej is not None
        assert rej["reason"] == "yana ishlash kerak"
        assert rej["approver_id"] == str(chain_actors["creator"])
        assert rej["round"] == 1

        listed = await client.get("/v1/tasks", params={"page_size": 200})
        assert listed.status_code == 200
        match = next(
            (t for t in listed.json()["items"] if t["id"] == str(task_id)),
            None,
        )
        assert match is not None
        assert match["last_rejection"] is not None
        assert match["last_rejection"]["reason"] == "yana ishlash kerak"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_reject_requires_reason(chain_actors, captured):
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"]
    )
    creator = await _get(chain_actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/reject", json={})
        assert r.status_code == 400
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_resubmit_starts_new_round(chain_actors, captured):
    """After reject + back to REVIEW, round 2 is created; round 1 preserved."""
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"]
    )
    creator = await _get(chain_actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/reject", json={"reason": "fix it"},
        )
        assert r.status_code == 200
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        t = await db.get(Task, task_id)
        t.status = TaskStatus.IN_REVIEW
        await approval_svc.start_approval_round(db, t)
        await db.commit()

        all_rows = await db.execute(
            select(TaskApproval).where(TaskApproval.task_id == task_id).order_by(
                TaskApproval.round.asc(), TaskApproval.level.asc()
            )
        )
        rows = list(all_rows.scalars().all())
    rounds = sorted({r.round for r in rows})
    assert rounds == [1, 2]
    round_2 = [r for r in rows if r.round == 2]
    assert len(round_2) == 1
    assert round_2[0].decision == TaskApprovalDecision.PENDING
    assert round_2[0].approver_id == chain_actors["creator"]


async def test_list_approvals_endpoint(chain_actors, captured):
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"]
    )
    creator = await _get(chain_actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.get(f"/v1/tasks/{task_id}/approvals")
        assert r.status_code == 200, r.text
        body = r.json()
        assert len(body) == 1
        assert body[0]["level"] == 0
        assert body[0]["approver_id"] == str(chain_actors["creator"])
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
