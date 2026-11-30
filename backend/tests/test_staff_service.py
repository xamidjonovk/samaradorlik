"""Scope resolution and weighted activity aggregation.

Run inside api container:
    docker compose exec api pytest backend/tests/test_staff_service.py -v
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete

from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
# Importing app.main (not directly used) registers every domain's ORM models
# with SQLAlchemy's declarative class registry before Department/User mappers
# configure. Without it, Department.tasks (a string-referenced relationship to
# Task) fails to resolve when this file is run standalone. Same pattern as
# test_staff_manager.py / test_staff_permission.py.
from app.main import app as _app  # noqa: F401
from app.domains.audit.models import AuditLog
from app.domains.departments.models import Department
from app.domains.users.models import User
from app.domains.staff.service import activity_series, resolve_scope

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def tree():
    """parent dept (head=boss) -> child dept (member=worker, ex_worker); plus an unrelated dept.

    `ex_worker` is deactivated (is_active=False, deleted_at set) — it exists
    to prove resolve_scope excludes offboarded staff from a head's scope.
    """
    parent_id, child_id, far_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    boss_id, worker_id, mid_id, far_user_id, admin_id, ex_worker_id = (
        uuid.uuid4() for _ in range(6)
    )

    async with AsyncSessionLocal() as db:
        try:
            db.add_all([
                Department(id=parent_id, name=f"SS_P_{parent_id.hex[:4]}", code=f"SP{parent_id.hex[:4]}"),
                Department(id=child_id, name=f"SS_C_{child_id.hex[:4]}", code=f"SC{child_id.hex[:4]}", parent_id=parent_id),
                Department(id=far_id, name=f"SS_F_{far_id.hex[:4]}", code=f"SF{far_id.hex[:4]}"),
            ])
            await db.flush()
            db.add_all([
                User(id=boss_id, username=f"ss_b_{boss_id.hex[:6]}", email=f"ss_b_{boss_id.hex[:6]}@t.test",
                     full_name="Boss", hashed_password="x",
                     role=Role.BOLIM_BOSHLIGHI, department_id=parent_id),
                User(id=mid_id, username=f"ss_m_{mid_id.hex[:6]}", email=f"ss_m_{mid_id.hex[:6]}@t.test",
                     full_name="Mid", hashed_password="x",
                     role=Role.XODIM, department_id=parent_id),
                User(id=worker_id, username=f"ss_w_{worker_id.hex[:6]}", email=f"ss_w_{worker_id.hex[:6]}@t.test",
                     full_name="Worker", hashed_password="x",
                     role=Role.XODIM, department_id=child_id),
                User(id=far_user_id, username=f"ss_f_{far_user_id.hex[:6]}", email=f"ss_f_{far_user_id.hex[:6]}@t.test",
                     full_name="Far", hashed_password="x",
                     role=Role.XODIM, department_id=far_id),
                User(id=admin_id, username=f"ss_a_{admin_id.hex[:6]}", email=f"ss_a_{admin_id.hex[:6]}@t.test",
                     full_name="Admin", hashed_password="x",
                     role=Role.SUPER_ADMIN, department_id=parent_id),
                User(id=ex_worker_id, username=f"ss_x_{ex_worker_id.hex[:6]}", email=f"ss_x_{ex_worker_id.hex[:6]}@t.test",
                     full_name="Ex Worker", hashed_password="x",
                     role=Role.XODIM, department_id=child_id,
                     is_active=False, deleted_at=datetime.now(timezone.utc)),
            ])
            await db.flush()
            parent = await db.get(Department, parent_id)
            parent.head_id = boss_id
            await db.commit()

            yield {"parent": parent_id, "child": child_id, "far": far_id,
                   "boss": boss_id, "mid": mid_id, "worker": worker_id, "far_user": far_user_id,
                   "admin": admin_id, "ex_worker": ex_worker_id}
        finally:
            async with AsyncSessionLocal() as cleanup_db:
                ids = [boss_id, mid_id, worker_id, far_user_id, admin_id, ex_worker_id]
                await cleanup_db.execute(delete(AuditLog).where(AuditLog.user_id.in_(ids)))
                for d in (parent_id, child_id, far_id):
                    dept = await cleanup_db.get(Department, d)
                    if dept:
                        dept.head_id = None
                await cleanup_db.flush()
                await cleanup_db.execute(delete(User).where(User.id.in_(ids)))
                await cleanup_db.execute(delete(Department).where(Department.id.in_([parent_id, child_id, far_id])))
                await cleanup_db.commit()


async def _user(db, uid):
    return await db.get(User, uid)


async def test_super_admin_scope_is_unbounded(tree):
    async with AsyncSessionLocal() as db:
        scope = await resolve_scope(db, await _user(db, tree["admin"]))
    assert scope is None, "super_admin scope must be None (unbounded)"


async def test_dept_head_sees_own_subtree(tree):
    async with AsyncSessionLocal() as db:
        scope = await resolve_scope(db, await _user(db, tree["boss"]))
    assert tree["boss"] in scope
    assert tree["mid"] in scope
    assert tree["worker"] in scope, "child-department members must be in the subtree"
    assert tree["far_user"] not in scope, "unrelated department must not leak"


async def test_dept_head_scope_excludes_deactivated_member(tree):
    """Offboarded staff (is_active=False, deleted_at set) must not appear in a head's scope."""
    async with AsyncSessionLocal() as db:
        scope = await resolve_scope(db, await _user(db, tree["boss"]))
    assert tree["ex_worker"] not in scope, "deactivated/deleted user leaked into department scope"


async def test_plain_employee_sees_only_self(tree):
    """Spec decision #9 — measured staff see their own measure, nothing more."""
    async with AsyncSessionLocal() as db:
        scope = await resolve_scope(db, await _user(db, tree["worker"]))
    assert scope == {tree["worker"]}


async def test_mid_manager_sees_own_reports(tree):
    """Has reports via manager_id but is not a dept head."""
    async with AsyncSessionLocal() as db:
        worker = await _user(db, tree["worker"])
        worker.manager_id = tree["mid"]
        await db.commit()
    async with AsyncSessionLocal() as db:
        scope = await resolve_scope(db, await _user(db, tree["mid"]))
    assert scope == {tree["mid"], tree["worker"]}


async def test_mid_manager_scope_excludes_deactivated_direct_report(tree):
    """Consistency with the dept-head branch: a mid-manager's own reports must
    also be filtered by is_active/deleted_at, not just a head's dept members."""
    async with AsyncSessionLocal() as db:
        worker = await _user(db, tree["worker"])
        worker.manager_id = tree["mid"]
        ex_worker = await _user(db, tree["ex_worker"])
        ex_worker.manager_id = tree["mid"]
        await db.commit()
    async with AsyncSessionLocal() as db:
        scope = await resolve_scope(db, await _user(db, tree["mid"]))
    assert tree["worker"] in scope, "active direct report must remain visible"
    assert tree["ex_worker"] not in scope, "deactivated direct report must not leak into scope"
    assert tree["mid"] in scope


async def test_deactivated_intermediate_manager_does_not_hide_active_descendants(tree):
    """Chain case: mid -> ex_worker (deactivated) -> worker (active, reports to ex_worker).

    A deactivated manager in the middle of the chain must act as a pass-through
    node during traversal, not an exclusion boundary — `worker` must remain
    reachable in `mid`'s scope even though `ex_worker` itself is excluded.
    """
    async with AsyncSessionLocal() as db:
        ex_worker = await _user(db, tree["ex_worker"])
        ex_worker.manager_id = tree["mid"]
        worker = await _user(db, tree["worker"])
        worker.manager_id = tree["ex_worker"]
        await db.commit()
    async with AsyncSessionLocal() as db:
        scope = await resolve_scope(db, await _user(db, tree["mid"]))
    assert tree["worker"] in scope, "active grandchild must stay reachable through a deactivated intermediate manager"
    assert tree["ex_worker"] not in scope, "deactivated intermediate manager must still be excluded from the result"
    assert tree["mid"] in scope


async def test_activity_series_applies_weights(tree):
    """response_submitted (10) + login (1) on one day = 11."""
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        db.add_all([
            AuditLog(entity_type="task", entity_id=str(uuid.uuid4()), action="response_submitted",
                     user_id=tree["worker"], created_at=now),
            AuditLog(entity_type="auth", entity_id=str(tree["worker"]), action="login",
                     user_id=tree["worker"], created_at=now),
        ])
        await db.commit()

    async with AsyncSessionLocal() as db:
        points = await activity_series(
            db, [tree["worker"]], (now - timedelta(days=1)).date(), (now + timedelta(days=1)).date()
        )
    assert sum(p.score for p in points) == 11
    assert sum(p.count for p in points) == 2


async def test_unknown_and_auto_actions_score_zero(tree):
    """Unweighted actions must contribute nothing — no blocklist involved."""
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        db.add_all([
            AuditLog(entity_type="task", entity_id=str(uuid.uuid4()), action="flag_delayed_auto",
                     user_id=tree["worker"], created_at=now),
            AuditLog(entity_type="task", entity_id=str(uuid.uuid4()), action="totally_new_action",
                     user_id=tree["worker"], created_at=now),
        ])
        await db.commit()

    async with AsyncSessionLocal() as db:
        points = await activity_series(
            db, [tree["worker"]], (now - timedelta(days=1)).date(), (now + timedelta(days=1)).date()
        )
    assert sum(p.score for p in points) == 0
    assert sum(p.count for p in points) == 0


async def test_rollup_equals_sum_of_members(tree):
    """A subtree series must equal the sum of its members' individual series."""
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        db.add_all([
            AuditLog(entity_type="task", entity_id=str(uuid.uuid4()), action="created",
                     user_id=tree["boss"], created_at=now),
            AuditLog(entity_type="task", entity_id=str(uuid.uuid4()), action="response_submitted",
                     user_id=tree["worker"], created_at=now),
        ])
        await db.commit()

    lo, hi = (now - timedelta(days=1)).date(), (now + timedelta(days=1)).date()
    async with AsyncSessionLocal() as db:
        combined = await activity_series(db, [tree["boss"], tree["worker"]], lo, hi)
        only_boss = await activity_series(db, [tree["boss"]], lo, hi)
        only_worker = await activity_series(db, [tree["worker"]], lo, hi)

    assert sum(p.score for p in combined) == sum(p.score for p in only_boss) + sum(p.score for p in only_worker)
    assert sum(p.score for p in combined) == 18  # created(8) + response_submitted(10)
