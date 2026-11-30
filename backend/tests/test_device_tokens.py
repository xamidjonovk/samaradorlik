"""Tests for device token registry (projects-5mu)."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.main import app
from app.domains.notifications.models import DeviceToken, DevicePlatform
from app.domains.users.models import User


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def users():
    u1_id = uuid.uuid4()
    u2_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(User(username=f"dt_u1_{u1_id.hex[:6]}", id=u1_id, email=f"dt_u1_{u1_id.hex[:6]}@t.test",
            full_name="DT User1", hashed_password="x",
            role=Role.XODIM, score=0,
        ))
        db.add(User(username=f"dt_u2_{u2_id.hex[:6]}", id=u2_id, email=f"dt_u2_{u2_id.hex[:6]}@t.test",
            full_name="DT User2", hashed_password="x",
            role=Role.XODIM, score=0,
        ))
        await db.commit()

    yield {"u1": u1_id, "u2": u2_id}

    async with AsyncSessionLocal() as db:
        await db.execute(delete(DeviceToken).where(DeviceToken.user_id.in_([u1_id, u2_id])))
        await db.execute(delete(User).where(User.id.in_([u1_id, u2_id])))
        await db.commit()


async def _client_for(user: User):
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _user(uid: uuid.UUID) -> User:
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


async def test_register_creates_device(users):
    u = await _user(users["u1"])
    client = await _client_for(u)
    try:
        r = await client.post(
            "/v1/notifications/devices",
            json={"platform": "ios", "fcm_token": f"tok_{uuid.uuid4().hex}", "app_version": "1.0.0"},
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["platform"] == "ios"
        assert body["app_version"] == "1.0.0"
        assert body["revoked_at"] is None
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_register_upsert_same_token(users):
    u = await _user(users["u1"])
    client = await _client_for(u)
    tok = f"tok_{uuid.uuid4().hex}"
    try:
        r1 = await client.post(
            "/v1/notifications/devices",
            json={"platform": "android", "fcm_token": tok, "app_version": "1.0.0"},
        )
        assert r1.status_code == 201
        id1 = r1.json()["id"]

        r2 = await client.post(
            "/v1/notifications/devices",
            json={"platform": "android", "fcm_token": tok, "app_version": "1.1.0"},
        )
        assert r2.status_code == 201
        assert r2.json()["id"] == id1
        assert r2.json()["app_version"] == "1.1.0"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_register_rebinds_token_to_new_user(users):
    tok = f"tok_{uuid.uuid4().hex}"

    u1 = await _user(users["u1"])
    c1 = await _client_for(u1)
    try:
        r1 = await c1.post(
            "/v1/notifications/devices",
            json={"platform": "ios", "fcm_token": tok},
        )
        assert r1.status_code == 201
        dev_id = r1.json()["id"]
    finally:
        await c1.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    u2 = await _user(users["u2"])
    c2 = await _client_for(u2)
    try:
        r2 = await c2.post(
            "/v1/notifications/devices",
            json={"platform": "ios", "fcm_token": tok},
        )
        assert r2.status_code == 201
        assert r2.json()["id"] == dev_id
        assert r2.json()["user_id"] == str(users["u2"])
    finally:
        await c2.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_heartbeat_updates_last_seen(users):
    u = await _user(users["u1"])
    client = await _client_for(u)
    try:
        r = await client.post(
            "/v1/notifications/devices",
            json={"platform": "ios", "fcm_token": f"tok_{uuid.uuid4().hex}"},
        )
        dev_id = r.json()["id"]
        seen1 = r.json()["last_seen_at"]

        r2 = await client.patch(
            f"/v1/notifications/devices/{dev_id}/heartbeat",
            json={"app_version": "2.0.0"},
        )
        assert r2.status_code == 200
        assert r2.json()["app_version"] == "2.0.0"
        assert r2.json()["last_seen_at"] >= seen1
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_heartbeat_other_user_404(users):
    tok = f"tok_{uuid.uuid4().hex}"
    u1 = await _user(users["u1"])
    c1 = await _client_for(u1)
    try:
        r = await c1.post(
            "/v1/notifications/devices",
            json={"platform": "ios", "fcm_token": tok},
        )
        dev_id = r.json()["id"]
    finally:
        await c1.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    u2 = await _user(users["u2"])
    c2 = await _client_for(u2)
    try:
        r = await c2.patch(
            f"/v1/notifications/devices/{dev_id}/heartbeat",
            json={},
        )
        assert r.status_code == 404
    finally:
        await c2.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_delete_soft_revokes(users):
    u = await _user(users["u1"])
    client = await _client_for(u)
    try:
        r = await client.post(
            "/v1/notifications/devices",
            json={"platform": "android", "fcm_token": f"tok_{uuid.uuid4().hex}"},
        )
        dev_id = r.json()["id"]

        r2 = await client.delete(f"/v1/notifications/devices/{dev_id}")
        assert r2.status_code == 204

        # heartbeat rejects revoked device
        r3 = await client.patch(
            f"/v1/notifications/devices/{dev_id}/heartbeat",
            json={},
        )
        assert r3.status_code == 404
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)

    async with AsyncSessionLocal() as db:
        res = await db.execute(select(DeviceToken).where(DeviceToken.id == uuid.UUID(dev_id)))
        dev = res.scalar_one()
        assert dev.revoked_at is not None


async def test_invalid_platform_rejected(users):
    u = await _user(users["u1"])
    client = await _client_for(u)
    try:
        r = await client.post(
            "/v1/notifications/devices",
            json={"platform": "web", "fcm_token": "tok_x"},
        )
        assert r.status_code == 422
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
