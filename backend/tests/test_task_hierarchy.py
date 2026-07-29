"""Hierarchical creator-chain (projects-rl1p) end-to-end.

Covers:
- 4-level approval scenario: hokim → boshlik → xodim1 → xodim2.
- Sub-task creation: deadline-bounded, assignee-on-parent rule, parent FK.
- Cascade-complete: descendants left in IN_REVIEW finalise on root completion.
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
from app.domains.notifications.models import Notification, NotificationSendLog
from app.domains.taskflow.models import TaskFlowRule
from app.domains.tasks import api as tasks_api
from app.domains.tasks.models import (
    Task,
    TaskApproval,
    TaskAssignee,
    TaskStatus,
)
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def actors(monkeypatch):
    """Hokim, boshlik, xodim1, xodim2 — minimal four-level user chain.

    Task-flow policy (app/domains/taskflow/service.py) is default-deny: an
    assigner may only assign users covered by an enabled TaskFlowRule matching
    their role. The live dev DB seeds exactly one rule ("Hokim":
    scope_role=RAHBAR, min_level=max_level=2, allow_cross_dept=True), so hokim
    and hokim's direct assignee (boshlik) are both pinned to level=2 to match
    it — no new RAHBAR rule needed. boshlik→xodim1 and xodim1→xodim2 each need
    their own rule since no rule covers BOLIM_BOSHLIGHI or XODIM assigners;
    those two rules are seeded here and torn down by id so they never leak
    into other tests/files.
    """
    hokim_id = uuid.uuid4()
    boshlik_id = uuid.uuid4()
    xodim1_id = uuid.uuid4()
    xodim2_id = uuid.uuid4()

    async def _capture(db, payload):  # noqa: ARG001
        return None

    monkeypatch.setattr(tasks_api.notifier, "publish", AsyncMock(side_effect=_capture))

    rule_ids: list[uuid.UUID] = []
    async with AsyncSessionLocal() as db:
        db.add_all([
            User(username=f"h_{hokim_id.hex[:6]}", id=hokim_id, email=f"h_{hokim_id.hex[:6]}@t.test",
                 full_name="Hokim", hashed_password="x", role=Role.RAHBAR, level=2,
                 score=100, is_active=True),
            User(username=f"b_{boshlik_id.hex[:6]}", id=boshlik_id, email=f"b_{boshlik_id.hex[:6]}@t.test",
                 full_name="Boshlik", hashed_password="x", role=Role.BOLIM_BOSHLIGHI, level=2,
                 score=100, is_active=True),
            User(username=f"x1_{xodim1_id.hex[:6]}", id=xodim1_id, email=f"x1_{xodim1_id.hex[:6]}@t.test",
                 full_name="Xodim1", hashed_password="x", role=Role.XODIM, level=5,
                 score=50, is_active=True),
            User(username=f"x2_{xodim2_id.hex[:6]}", id=xodim2_id, email=f"x2_{xodim2_id.hex[:6]}@t.test",
                 full_name="Xodim2", hashed_password="x", role=Role.XODIM, level=5,
                 score=50, is_active=True),
        ])
        boshlik_rule = TaskFlowRule(
            name="test-hierarchy-boshlik-to-xodim",
            scope_role=Role.BOLIM_BOSHLIGHI,
            scope_department_id=None,
            min_level=5, max_level=5,
            allow_cross_dept=True,
            allow_assign_creator=False,
            enabled=True,
            priority=1,
        )
        xodim_rule = TaskFlowRule(
            name="test-hierarchy-xodim-to-xodim",
            scope_role=Role.XODIM,
            scope_department_id=None,
            min_level=5, max_level=5,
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
        rows = await db.execute(
            select(Task.id).where(Task.creator_id.in_(ids))
        )
        for (tid,) in rows.all():
            await db.execute(delete(TaskApproval).where(TaskApproval.task_id == tid))
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
        await db.execute(delete(Task).where(Task.creator_id.in_(ids)))
        await db.execute(delete(User).where(User.id.in_(ids)))
        await db.execute(delete(TaskFlowRule).where(TaskFlowRule.id.in_(rule_ids)))
        await db.commit()


async def _client_for(user_id: uuid.UUID) -> AsyncClient:
    async with AsyncSessionLocal() as db:
        user = await db.get(User, user_id)
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _create_task(client: AsyncClient, **kwargs) -> dict:
    r = await client.post("/v1/tasks", json=kwargs)
    assert r.status_code == 201, r.text
    return r.json()


async def _push_status(client: AsyncClient, tid: str, status: str) -> dict:
    r = await client.post(f"/v1/tasks/{tid}/status", json={"status": status})
    assert r.status_code == 200, r.text
    return r.json()


async def _approve(client: AsyncClient, tid: str) -> dict:
    r = await client.post(f"/v1/tasks/{tid}/approve", json={"reason": "OK"})
    assert r.status_code == 200, r.text
    return r.json()


async def test_four_level_happy_path(actors):
    """Walk the spec scenario top-to-bottom and approve back up."""
    deadline = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()

    # hokim creates root A → boshlik
    hokim = await _client_for(actors["hokim"])
    try:
        a = await _create_task(
            hokim,
            title="Root A",
            assignee_ids=[str(actors["boshlik"])],
            deadline=deadline,
        )
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)
    a_id = a["id"]
    assert a["parent_task_id"] is None

    # boshlik claims A, creates sub-task B → xodim1
    boshlik = await _client_for(actors["boshlik"])
    try:
        await _push_status(boshlik, a_id, "in_progress")
        b = await _create_task(
            boshlik,
            title="Sub B",
            assignee_ids=[str(actors["xodim1"])],
            parent_task_id=a_id,
            deadline=(datetime.now(timezone.utc) + timedelta(days=8)).isoformat(),
        )
    finally:
        await boshlik.aclose()
        app.dependency_overrides.pop(get_current_user, None)
    b_id = b["id"]
    assert b["parent_task_id"] == a_id

    # xodim1 claims B, creates sub-task C → xodim2
    x1 = await _client_for(actors["xodim1"])
    try:
        await _push_status(x1, b_id, "in_progress")
        c = await _create_task(
            x1,
            title="Sub C",
            assignee_ids=[str(actors["xodim2"])],
            parent_task_id=b_id,
            deadline=(datetime.now(timezone.utc) + timedelta(days=6)).isoformat(),
        )
    finally:
        await x1.aclose()
        app.dependency_overrides.pop(get_current_user, None)
    c_id = c["id"]
    assert c["parent_task_id"] == b_id

    # xodim2 → IN_PROGRESS → IN_REVIEW on C
    x2 = await _client_for(actors["xodim2"])
    try:
        await _push_status(x2, c_id, "in_progress")
        await _push_status(x2, c_id, "in_review")
    finally:
        await x2.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    # xodim1 (creator of C) approves → C COMPLETED
    x1 = await _client_for(actors["xodim1"])
    try:
        await _approve(x1, c_id)
        await _push_status(x1, b_id, "in_review")
    finally:
        await x1.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        assert (await db.get(Task, uuid.UUID(c_id))).status == TaskStatus.COMPLETED

    # boshlik (creator of B) approves → B COMPLETED
    boshlik = await _client_for(actors["boshlik"])
    try:
        await _approve(boshlik, b_id)
        await _push_status(boshlik, a_id, "in_review")
    finally:
        await boshlik.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        assert (await db.get(Task, uuid.UUID(b_id))).status == TaskStatus.COMPLETED

    # hokim (creator of A) approves → A COMPLETED
    hokim = await _client_for(actors["hokim"])
    try:
        await _approve(hokim, a_id)
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        a_row = await db.get(Task, uuid.UUID(a_id))
        b_row = await db.get(Task, uuid.UUID(b_id))
        c_row = await db.get(Task, uuid.UUID(c_id))
        assert a_row.status == TaskStatus.COMPLETED
        assert b_row.status == TaskStatus.COMPLETED
        assert c_row.status == TaskStatus.COMPLETED


async def test_subtask_deadline_must_be_within_parent(actors):
    parent_deadline = datetime.now(timezone.utc) + timedelta(days=5)
    hokim = await _client_for(actors["hokim"])
    try:
        a = await _create_task(
            hokim,
            title="Root",
            assignee_ids=[str(actors["boshlik"])],
            deadline=parent_deadline.isoformat(),
        )
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    boshlik = await _client_for(actors["boshlik"])
    try:
        r = await boshlik.post(
            "/v1/tasks",
            json={
                "title": "Bad sub",
                "assignee_ids": [str(actors["xodim1"])],
                "parent_task_id": a["id"],
                "deadline": (parent_deadline + timedelta(days=1)).isoformat(),
            },
        )
    finally:
        await boshlik.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 400
    assert "deadline" in r.json()["detail"].lower()


async def test_subtask_creator_must_be_parent_assignee(actors):
    """xodim2 is NOT on root A's assignees; cannot create sub-task under A."""
    deadline = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    hokim = await _client_for(actors["hokim"])
    try:
        a = await _create_task(
            hokim,
            title="Root",
            assignee_ids=[str(actors["boshlik"])],
            deadline=deadline,
        )
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    x2 = await _client_for(actors["xodim2"])
    try:
        r = await x2.post(
            "/v1/tasks",
            json={
                "title": "Stranger sub",
                "assignee_ids": [str(actors["xodim1"])],
                "parent_task_id": a["id"],
            },
        )
    finally:
        await x2.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert r.status_code == 403


async def test_cascade_completes_pending_descendants(actors):
    """Defensive: descendant left in IN_REVIEW flips to COMPLETED when its
    ancestor's creator completes the ancestor task."""
    deadline = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()

    hokim = await _client_for(actors["hokim"])
    try:
        a = await _create_task(
            hokim, title="Root", assignee_ids=[str(actors["boshlik"])], deadline=deadline,
        )
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    boshlik = await _client_for(actors["boshlik"])
    try:
        await _push_status(boshlik, a["id"], "in_progress")
        b = await _create_task(
            boshlik, title="Sub", assignee_ids=[str(actors["xodim1"])], parent_task_id=a["id"],
        )
    finally:
        await boshlik.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    x1 = await _client_for(actors["xodim1"])
    try:
        await _push_status(x1, b["id"], "in_progress")
        await _push_status(x1, b["id"], "in_review")
    finally:
        await x1.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    # Skip B approval; jump straight to A completion via boshlik → review,
    # hokim approve. Cascade should still finalise B.
    boshlik = await _client_for(actors["boshlik"])
    try:
        await _push_status(boshlik, a["id"], "in_review")
    finally:
        await boshlik.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    hokim = await _client_for(actors["hokim"])
    try:
        await _approve(hokim, a["id"])
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        a_row = await db.get(Task, uuid.UUID(a["id"]))
        b_row = await db.get(Task, uuid.UUID(b["id"]))
        assert a_row.status == TaskStatus.COMPLETED
        assert b_row.status == TaskStatus.COMPLETED


async def test_children_endpoint_returns_direct_descendants(actors):
    deadline = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    hokim = await _client_for(actors["hokim"])
    try:
        a = await _create_task(
            hokim, title="Root", assignee_ids=[str(actors["boshlik"])], deadline=deadline,
        )
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    boshlik = await _client_for(actors["boshlik"])
    try:
        await _push_status(boshlik, a["id"], "in_progress")
        b1 = await _create_task(
            boshlik, title="B1", assignee_ids=[str(actors["xodim1"])], parent_task_id=a["id"],
        )
        b2 = await _create_task(
            boshlik, title="B2", assignee_ids=[str(actors["xodim2"])], parent_task_id=a["id"],
        )
        r = await boshlik.get(f"/v1/tasks/{a['id']}/children")
        assert r.status_code == 200, r.text
        ids = {item["id"] for item in r.json()}
        assert ids == {b1["id"], b2["id"]}
    finally:
        await boshlik.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_ancestors_endpoint_walks_to_root(actors):
    deadline = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    hokim = await _client_for(actors["hokim"])
    try:
        a = await _create_task(
            hokim, title="A", assignee_ids=[str(actors["boshlik"])], deadline=deadline,
        )
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    boshlik = await _client_for(actors["boshlik"])
    try:
        await _push_status(boshlik, a["id"], "in_progress")
        b = await _create_task(
            boshlik, title="B", assignee_ids=[str(actors["xodim1"])], parent_task_id=a["id"],
        )
    finally:
        await boshlik.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    x1 = await _client_for(actors["xodim1"])
    try:
        await _push_status(x1, b["id"], "in_progress")
        c = await _create_task(
            x1, title="C", assignee_ids=[str(actors["xodim2"])], parent_task_id=b["id"],
        )
        r = await x1.get(f"/v1/tasks/{c['id']}/ancestors")
        assert r.status_code == 200, r.text
        chain = r.json()
        # root → ... → current
        assert [item["id"] for item in chain] == [a["id"], b["id"], c["id"]]
    finally:
        await x1.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def _build_three_level_chain(actors):
    """Helper: A(hokim→boshlik) → B(boshlik→xodim1) → C(xodim1→xodim2).

    Mirrors the projects-r4x6 spec: alpha/beta/gamma chain with creator
    delegation at each step. Returns dict of task ids."""
    deadline = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    hokim = await _client_for(actors["hokim"])
    try:
        a = await _create_task(
            hokim, title="alpha", assignee_ids=[str(actors["boshlik"])], deadline=deadline,
        )
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    boshlik = await _client_for(actors["boshlik"])
    try:
        await _push_status(boshlik, a["id"], "in_progress")
        b = await _create_task(
            boshlik,
            title="beta",
            assignee_ids=[str(actors["xodim1"])],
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
            x1,
            title="gamma",
            assignee_ids=[str(actors["xodim2"])],
            parent_task_id=b["id"],
            deadline=(datetime.now(timezone.utc) + timedelta(days=6)).isoformat(),
        )
    finally:
        await x1.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    return {"a": a["id"], "b": b["id"], "c": c["id"]}


async def test_list_scope_mine_strict_creator_or_assignee(actors):
    """projects-r4x6: flat list contains ONLY tasks where caller is creator
    or assignee. Sub-tasks delegated further down the chain do NOT leak."""
    ids = await _build_three_level_chain(actors)

    async def _list(uid):
        client = await _client_for(uid)
        try:
            r = await client.get("/v1/tasks")
            assert r.status_code == 200, r.text
            return {t["id"] for t in r.json()["items"]}
        finally:
            await client.aclose()
            app.dependency_overrides.pop(get_current_user, None)

    hokim_ids = await _list(actors["hokim"])
    boshlik_ids = await _list(actors["boshlik"])
    x1_ids = await _list(actors["xodim1"])
    x2_ids = await _list(actors["xodim2"])

    # A: creator of alpha only — must NOT see beta or gamma in flat list.
    assert ids["a"] in hokim_ids
    assert ids["b"] not in hokim_ids
    assert ids["c"] not in hokim_ids

    # B: assignee of alpha + creator of beta — sees both, not gamma.
    assert ids["a"] in boshlik_ids
    assert ids["b"] in boshlik_ids
    assert ids["c"] not in boshlik_ids

    # C: assignee of beta + creator of gamma — sees both, not alpha.
    assert ids["a"] not in x1_ids
    assert ids["b"] in x1_ids
    assert ids["c"] in x1_ids

    # D: assignee of gamma only.
    assert ids["a"] not in x2_ids
    assert ids["b"] not in x2_ids
    assert ids["c"] in x2_ids


async def test_list_scope_all_requires_elevated_role(actors):
    """projects-r4x6: scope=all is gated to RAHBAR/SUPER_ADMIN."""
    x1 = await _client_for(actors["xodim1"])
    try:
        r = await x1.get("/v1/tasks?scope=all")
        assert r.status_code == 403
    finally:
        await x1.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    hokim = await _client_for(actors["hokim"])
    try:
        r = await hokim.get("/v1/tasks?scope=all")
        assert r.status_code == 200
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_descendants_endpoint_returns_full_subtree(actors):
    """projects-r4x6: hierarchy drill-down. Ancestor (hokim) hits the
    descendants endpoint on their root task and gets the full subtree
    including grand-descendants they would NOT see in the flat list."""
    ids = await _build_three_level_chain(actors)

    hokim = await _client_for(actors["hokim"])
    try:
        r = await hokim.get(f"/v1/tasks/{ids['a']}/descendants")
        assert r.status_code == 200, r.text
        items = r.json()
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    by_id = {item["id"]: item for item in items}
    # alpha is root, not part of its own descendants.
    assert ids["a"] not in by_id
    assert ids["b"] in by_id
    assert ids["c"] in by_id
    assert by_id[ids["b"]]["parent_task_id"] == ids["a"]
    assert by_id[ids["c"]]["parent_task_id"] == ids["b"]


async def _start_and_submit_response(uid: uuid.UUID, tid: str, comment: str):
    """Push task to IN_PROGRESS (idempotent) then submit a TaskResponse."""
    client = await _client_for(uid)
    try:
        async with AsyncSessionLocal() as db:
            t = await db.get(Task, uuid.UUID(tid))
            already_in_progress = t.status == TaskStatus.IN_PROGRESS
        if not already_in_progress:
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


async def test_descendant_responses_aggregates_subtree(actors):
    """projects-xehn: root creator (hokim) sees TaskResponses submitted on
    every descendant in one call. Excludes responses on the root itself."""
    ids = await _build_three_level_chain(actors)

    # xodim1 submits on B (depth 1), xodim2 on C (depth 2)
    await _start_and_submit_response(actors["xodim1"], ids["b"], "B-javob")
    await _start_and_submit_response(actors["xodim2"], ids["c"], "C-javob")

    hokim = await _client_for(actors["hokim"])
    try:
        r = await hokim.get(f"/v1/tasks/{ids['a']}/descendant-responses")
        assert r.status_code == 200, r.text
        items = r.json()
    finally:
        await hokim.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    by_task = {it["task_id"]: it for it in items}
    assert ids["a"] not in by_task  # root excluded
    assert by_task[ids["b"]]["comment"] == "B-javob"
    assert by_task[ids["b"]]["sub_task"]["depth"] == 1
    assert by_task[ids["b"]]["sub_task"]["title"] == "beta"
    assert by_task[ids["c"]]["comment"] == "C-javob"
    assert by_task[ids["c"]]["sub_task"]["depth"] == 2
    assert by_task[ids["c"]]["sub_task"]["title"] == "gamma"


async def test_descendant_responses_creator_chain_only(actors):
    """Non-chain user (assignee-only) cannot read aggregated descendant
    responses on a root they don't create."""
    ids = await _build_three_level_chain(actors)
    await _start_and_submit_response(actors["xodim2"], ids["c"], "leaf")

    # xodim2 is assignee of gamma but creator of nothing in A's chain.
    x2 = await _client_for(actors["xodim2"])
    try:
        r = await x2.get(f"/v1/tasks/{ids['a']}/descendant-responses")
        assert r.status_code == 403
    finally:
        await x2.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_descendant_responses_mid_chain_creator_sees_own_subtree(actors):
    """boshlik (creator of B) cannot view descendants of A but CAN view
    descendants of B — endpoint scopes to caller's own creator subtree."""
    ids = await _build_three_level_chain(actors)
    await _start_and_submit_response(actors["xodim2"], ids["c"], "C-only")

    boshlik = await _client_for(actors["boshlik"])
    try:
        r_a = await boshlik.get(f"/v1/tasks/{ids['a']}/descendant-responses")
        assert r_a.status_code == 403
        r_b = await boshlik.get(f"/v1/tasks/{ids['b']}/descendant-responses")
        assert r_b.status_code == 200, r_b.text
        items = r_b.json()
    finally:
        await boshlik.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    assert len(items) == 1
    assert items[0]["task_id"] == ids["c"]
    assert items[0]["sub_task"]["depth"] == 1  # C is direct child of B


async def test_descendant_responses_empty_for_leaf(actors):
    """Creator on a task with no descendants gets empty list, not 404."""
    ids = await _build_three_level_chain(actors)
    x1 = await _client_for(actors["xodim1"])
    try:
        # xodim1 creates gamma → no descendants beneath it.
        r = await x1.get(f"/v1/tasks/{ids['c']}/descendant-responses")
        assert r.status_code == 200, r.text
        assert r.json() == []
    finally:
        await x1.aclose()
        app.dependency_overrides.pop(get_current_user, None)
