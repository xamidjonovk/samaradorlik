"""Tests for notification_policy admin CRUD (projects-gna)."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.main import app
from app.domains.audit.models import AuditLog
from app.domains.notifications.models import NotificationPolicy
from app.domains.users.models import User


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def users():
    admin_id = uuid.uuid4()
    emp_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(User(username=f"np_adm_{admin_id.hex[:6]}", id=admin_id, email=f"np_adm_{admin_id.hex[:6]}@t.test",
            full_name="NP Admin", hashed_password="x",
            role=Role.SUPER_ADMIN, score=0,
        ))
        db.add(User(username=f"np_emp_{emp_id.hex[:6]}", id=emp_id, email=f"np_emp_{emp_id.hex[:6]}@t.test",
            full_name="NP Emp", hashed_password="x",
            role=Role.XODIM, score=0,
        ))
        await db.commit()

    yield {"admin_id": admin_id, "emp_id": emp_id}

    async with AsyncSessionLocal() as db:
        await db.execute(delete(User).where(User.id.in_([admin_id, emp_id])))
        # scrub any test-only policies
        await db.execute(
            delete(NotificationPolicy).where(
                NotificationPolicy.event_type.like("test.%")
            )
        )
        await db.execute(
            delete(AuditLog).where(AuditLog.entity_type == "notification_policy")
        )
        await db.commit()


async def _client_for(user: User):
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _user(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def test_list_returns_seeded_defaults(users):
    admin = await _user(users["admin_id"])
    client = await _client_for(admin)
    try:
        r = await client.get("/v1/admin/notification-policies")
        assert r.status_code == 200
        evs = {p["event_type"] for p in r.json()}
        # seed rows from migration
        assert "task.assigned" in evs
        assert "blocker.created" in evs
        assert "kpi.weekly" in evs
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_get_single_policy(users):
    admin = await _user(users["admin_id"])
    client = await _client_for(admin)
    try:
        r = await client.get("/v1/admin/notification-policies/task.overdue")
        assert r.status_code == 200
        assert r.json()["priority"] == "high"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_get_missing_returns_404(users):
    admin = await _user(users["admin_id"])
    client = await _client_for(admin)
    try:
        r = await client.get("/v1/admin/notification-policies/does.not.exist")
        assert r.status_code == 404
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_put_creates_new_policy_and_audits(users):
    admin = await _user(users["admin_id"])
    client = await _client_for(admin)
    try:
        r = await client.put(
            "/v1/admin/notification-policies/test.newev",
            json={
                "enabled": True,
                "priority": "high",
                "ttl_seconds": 3600,
                "ios_interruption_level": "time_sensitive",
                "require_biometric_unlock": True,
                "quiet_hours_start": 22,
                "quiet_hours_end": 7,
            },
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["priority"] == "high"
        assert body["ttl_seconds"] == 3600
        assert body["require_biometric_unlock"] is True
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        audit = await db.execute(
            select(AuditLog).where(
                AuditLog.entity_type == "notification_policy",
                AuditLog.entity_id == "test.newev",
            )
        )
        rows = audit.scalars().all()
        assert len(rows) == 1
        assert rows[0].action == "created"
        assert rows[0].old_data is None
        assert rows[0].new_data["priority"] == "high"


async def test_put_updates_existing_and_audits_old_new(users):
    admin = await _user(users["admin_id"])
    client = await _client_for(admin)
    try:
        r1 = await client.put(
            "/v1/admin/notification-policies/task.review",
            json={
                "enabled": False,
                "priority": "low",
                "ttl_seconds": 600,
                "ios_interruption_level": "passive",
            },
        )
        assert r1.status_code == 200
        assert r1.json()["enabled"] is False
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        audit = await db.execute(
            select(AuditLog).where(
                AuditLog.entity_type == "notification_policy",
                AuditLog.entity_id == "task.review",
            )
        )
        rows = audit.scalars().all()
        assert any(r.action == "updated" for r in rows)
        updated = [r for r in rows if r.action == "updated"][-1]
        assert updated.old_data is not None
        assert updated.old_data["priority"] == "high"  # seed value
        assert updated.new_data["priority"] == "low"
        # restore seed so other tests don't see drift
        res = await db.execute(
            select(NotificationPolicy).where(
                NotificationPolicy.event_type == "task.review"
            )
        )
        p = res.scalar_one()
        from app.domains.notifications.models import IOSInterruptionLevel, PushPriority
        p.enabled = True
        p.priority = PushPriority.HIGH
        p.ttl_seconds = 86400
        p.ios_interruption_level = IOSInterruptionLevel.TIME_SENSITIVE
        await db.commit()


async def test_quiet_hours_pair_validation(users):
    admin = await _user(users["admin_id"])
    client = await _client_for(admin)
    try:
        r = await client.put(
            "/v1/admin/notification-policies/test.qh",
            json={
                "enabled": True,
                "priority": "normal",
                "ttl_seconds": 3600,
                "ios_interruption_level": "active",
                "quiet_hours_start": 22,
                # missing end
            },
        )
        assert r.status_code == 422
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_put_response_includes_last_modifier_and_list_surfaces_it(users):
    admin = await _user(users["admin_id"])
    client = await _client_for(admin)
    try:
        put = await client.put(
            "/v1/admin/notification-policies/test.modifier",
            json={
                "enabled": True,
                "priority": "normal",
                "ttl_seconds": 3600,
                "ios_interruption_level": "active",
            },
        )
        assert put.status_code == 200, put.text
        assert put.json()["last_modified_by_email"] == admin.email

        lst = await client.get("/v1/admin/notification-policies")
        assert lst.status_code == 200
        row = next(p for p in lst.json() if p["event_type"] == "test.modifier")
        assert row["last_modified_by_email"] == admin.email

        one = await client.get("/v1/admin/notification-policies/test.modifier")
        assert one.status_code == 200
        assert one.json()["last_modified_by_email"] == admin.email
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_non_admin_forbidden(users):
    emp = await _user(users["emp_id"])
    client = await _client_for(emp)
    try:
        r1 = await client.get("/v1/admin/notification-policies")
        assert r1.status_code == 403
        r2 = await client.put(
            "/v1/admin/notification-policies/test.newev2",
            json={
                "enabled": True,
                "priority": "normal",
                "ttl_seconds": 3600,
                "ios_interruption_level": "active",
            },
        )
        assert r2.status_code == 403
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
