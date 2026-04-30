"""Multi-level approval chain (projects-67t / TASK_FLOW.md §9)."""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401
from app.domains.audit.models import AuditLog
from app.domains.auth.deps import get_current_user
from app.domains.departments.models import Department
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
    rahbar_id = uuid.uuid4()
    parent_head_id = uuid.uuid4()
    leaf_head_id = uuid.uuid4()
    creator_id = uuid.uuid4()
    executor_id = uuid.uuid4()
    parent_dept_id = uuid.uuid4()
    leaf_dept_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(id=rahbar_id, email=f"r_{rahbar_id.hex[:6]}@t.test",
                 full_name="Rahbar", hashed_password="x", role=Role.RAHBAR, score=0, is_active=True),
            User(id=parent_head_id, email=f"ph_{parent_head_id.hex[:6]}@t.test",
                 full_name="Parent Head", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
            User(id=leaf_head_id, email=f"lh_{leaf_head_id.hex[:6]}@t.test",
                 full_name="Leaf Head", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
            User(id=creator_id, email=f"c_{creator_id.hex[:6]}@t.test",
                 full_name="Creator", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, score=0, is_active=True),
            User(id=executor_id, email=f"e_{executor_id.hex[:6]}@t.test",
                 full_name="Executor", hashed_password="x", role=Role.XODIM, score=0, is_active=True),
        ])
        await db.flush()
        db.add_all([
            Department(id=parent_dept_id, name="Parent Dept", head_id=parent_head_id),
            Department(id=leaf_dept_id, name="Leaf Dept", parent_id=parent_dept_id, head_id=leaf_head_id),
        ])
        await db.commit()
    yield {
        "rahbar": rahbar_id,
        "parent_head": parent_head_id,
        "leaf_head": leaf_head_id,
        "creator": creator_id,
        "executor": executor_id,
        "leaf_dept": leaf_dept_id,
        "parent_dept": parent_dept_id,
    }
    async with AsyncSessionLocal() as db:
        all_uids = [rahbar_id, parent_head_id, leaf_head_id, creator_id, executor_id]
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
        await db.execute(delete(Department).where(Department.id.in_([leaf_dept_id, parent_dept_id])))
        await db.execute(delete(User).where(User.id.in_(all_uids)))
        await db.commit()


@pytest.fixture
def captured(monkeypatch):
    pushes: list[dict] = []
    monkeypatch.setattr(
        "app.domains.notifications.consumer.enqueue_push",
        lambda **kw: pushes.append(kw),
    )
    monkeypatch.setattr(
        "app.domains.notifications.consumer.kafka_publish_notification",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(tasks_api, "publish_task_status_changed", AsyncMock(return_value=None))
    return pushes


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _make_review_task(creator_id, executor_id, leaf_dept_id) -> uuid.UUID:
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="approval target",
            creator_id=creator_id,
            department_id=leaf_dept_id,
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id, user_id=executor_id, status=TaskStatus.IN_PROGRESS))
        await db.commit()
        # Move to REVIEW + start chain via service (mirrors update_status path)
        task = await db.get(Task, task_id)
        task.status = TaskStatus.IN_REVIEW
        await approval_svc.start_approval_round(db, task)
        await db.commit()
    return task_id


async def _get(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def test_chain_built_in_correct_order(chain_actors, captured):
    """leaf_head (level 0) → parent_head (level 1) → some_rahbar (level 2).

    The exact Rahbar at top can vary if other Rahbars exist in the DB (seed
    data, parallel-test leftovers); we assert structure + role rather than
    a specific id.
    """
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"], chain_actors["leaf_dept"]
    )
    async with AsyncSessionLocal() as db:
        rows = await approval_svc.get_active_round(db, task_id)
        top_user = await db.get(User, rows[2].approver_id)
    assert len(rows) == 3
    assert rows[0].approver_id == chain_actors["leaf_head"]
    assert rows[0].level == 0
    assert rows[1].approver_id == chain_actors["parent_head"]
    assert rows[1].level == 1
    assert rows[2].level == 2
    assert top_user is not None and top_user.role == Role.RAHBAR
    assert all(r.decision == TaskApprovalDecision.PENDING for r in rows)


async def test_full_approval_path(chain_actors, captured):
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"], chain_actors["leaf_dept"]
    )
    async with AsyncSessionLocal() as db:
        rows = await approval_svc.get_active_round(db, task_id)
    approver_uids = [r.approver_id for r in rows]

    for level, uid in enumerate(approver_uids):
        user = await _get(uid)
        client = await _client_for(user)
        try:
            r = await client.post(
                f"/v1/tasks/{task_id}/approve", json={"reason": f"L{level} OK"},
            )
            assert r.status_code == 200, r.text
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        assert await approval_svc.is_chain_fully_approved(db, task_id) is True
        # Status remains REVIEW — completion is creator-only (ck0)
        t = await db.get(Task, task_id)
        assert t.status == TaskStatus.IN_REVIEW


async def test_skip_levels_rejected(chain_actors, captured):
    """Mid-chain approver cannot approve before lower levels."""
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"], chain_actors["leaf_dept"]
    )
    rahbar = await _get(chain_actors["rahbar"])
    client = await _client_for(rahbar)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/approve", json={})
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_non_approver_blocked(chain_actors, captured):
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"], chain_actors["leaf_dept"]
    )
    executor = await _get(chain_actors["executor"])
    client = await _client_for(executor)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/approve", json={})
        assert r.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_reject_reverts_to_in_progress_and_marks_rest_stale(chain_actors, captured):
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"], chain_actors["leaf_dept"]
    )
    leaf = await _get(chain_actors["leaf_head"])
    client = await _client_for(leaf)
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
        decisions = [r.decision for r in rows]
        assert decisions[0] == TaskApprovalDecision.REJECTED
        # remaining levels marked STALE
        assert all(d == TaskApprovalDecision.STALE for d in decisions[1:])
        assert await approval_svc.is_chain_fully_approved(db, task_id) is False


async def test_reject_requires_reason(chain_actors, captured):
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"], chain_actors["leaf_dept"]
    )
    leaf = await _get(chain_actors["leaf_head"])
    client = await _client_for(leaf)
    try:
        r = await client.post(f"/v1/tasks/{task_id}/reject", json={})
        assert r.status_code == 400
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_resubmit_starts_new_round(chain_actors, captured):
    """After reject + back to REVIEW, a new round (round=2) is created;
    round 1 history is preserved."""
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"], chain_actors["leaf_dept"]
    )
    # Reject round 1
    leaf = await _get(chain_actors["leaf_head"])
    client = await _client_for(leaf)
    try:
        r = await client.post(
            f"/v1/tasks/{task_id}/reject", json={"reason": "fix it"},
        )
        assert r.status_code == 200
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    # Simulate executor moves to REVIEW again — start another round directly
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
    assert len(round_2) == 3
    assert all(r.decision == TaskApprovalDecision.PENDING for r in round_2)


async def test_list_approvals_endpoint(chain_actors, captured):
    task_id = await _make_review_task(
        chain_actors["creator"], chain_actors["executor"], chain_actors["leaf_dept"]
    )
    creator = await _get(chain_actors["creator"])
    client = await _client_for(creator)
    try:
        r = await client.get(f"/v1/tasks/{task_id}/approvals")
        assert r.status_code == 200, r.text
        body = r.json()
        assert len(body) == 3
        assert [row["level"] for row in body] == [0, 1, 2]
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_creator_excluded_from_chain(chain_actors, captured):
    """If creator IS the leaf_head, that level is skipped — can't approve own."""
    task_id = uuid.uuid4()
    # Make the leaf_head be the creator
    creator_id = chain_actors["leaf_head"]
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id, title="self-loop check",
            creator_id=creator_id,
            department_id=chain_actors["leaf_dept"],
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.flush()
        db.add(TaskAssignee(task_id=task_id, user_id=chain_actors["executor"], status=TaskStatus.IN_PROGRESS))
        await db.commit()
        t = await db.get(Task, task_id)
        t.status = TaskStatus.IN_REVIEW
        rows = await approval_svc.start_approval_round(db, t)
        await db.commit()

    approver_ids = [r.approver_id for r in rows]
    assert creator_id not in approver_ids
    assert chain_actors["parent_head"] in approver_ids
    # Chain length should be 2: parent_head (after creator-as-leaf-head was
    # skipped) + a Rahbar at the top. Whichever Rahbar gets selected first
    # may vary across other tests' fixtures, so assert structure not identity.
    assert len(approver_ids) == 2

    async with AsyncSessionLocal() as db:
        await db.execute(delete(TaskApproval).where(TaskApproval.task_id == task_id))
        await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == task_id))
        await db.execute(delete(Task).where(Task.id == task_id))
        await db.commit()
