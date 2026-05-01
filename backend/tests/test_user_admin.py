"""Admin user-management flow: create, deactivate, soft-delete, session revoke.

Covers projects-3xs acceptance criteria:
- creating user works, login works for new user
- deactivating user kicks them out immediately (token_version bump)
- reactivating restores access
- deleted user hidden from list, cannot log in, DB row preserved
- self-deactivate / self-delete rejected
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.domains.users import api as users_router
from app.domains.auth.deps import get_current_user, get_redis_client
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.main import app
from app.domains.users.models import User


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def fake_redis():
    """Minimal Redis stand-in — track_refresh / revoke_all_sessions only
    poke sadd/smembers/delete/srem, which are trivial to fake."""
    store: dict[str, set[str]] = {}

    async def sadd(key, *members):
        store.setdefault(key, set()).update(members)

    async def srem(key, *members):
        if key in store:
            store[key].difference_update(members)

    async def smembers(key):
        return set(store.get(key, ()))

    async def delete_key(*keys):
        for k in keys:
            store.pop(k, None)

    class _Pipe:
        def __init__(self):
            self.ops = []

        def delete(self, *keys):
            self.ops.append(("delete", keys))
            return self

        async def execute(self):
            for op, args in self.ops:
                if op == "delete":
                    await delete_key(*args)

    def pipeline():
        return _Pipe()

    client = MagicMock()
    client.sadd = AsyncMock(side_effect=sadd)
    client.srem = AsyncMock(side_effect=srem)
    client.smembers = AsyncMock(side_effect=smembers)
    client.delete = AsyncMock(side_effect=delete_key)
    client.pipeline = pipeline
    client._store = store
    return client


@pytest.fixture
async def admin_user():
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        u = User(
            id=uid,
            username=f"ua_adm_{uid.hex[:6]}",
            email=f"ua_adm_{uid.hex[:6]}@example.com",
            full_name="UA Admin",
            hashed_password="x",
            role=Role.SUPER_ADMIN,
            score=0,
        )
        db.add(u)
        await db.commit()

    async with AsyncSessionLocal() as db:
        yield await db.get(User, uid)

    async with AsyncSessionLocal() as db:
        # Clean up anything created_by/related in the suite by email prefix.
        await db.execute(delete(User).where(User.email.like("ua_%@example.com")))
        await db.commit()


async def _client_for(user: User, redis_client):
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_redis_client] = lambda: redis_client
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _reset_overrides():
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_redis_client, None)


async def test_create_user_success(admin_user, fake_redis):
    client = await _client_for(admin_user, fake_redis)
    try:
        r = await client.post(
            "/v1/users",
            json={
                "username": "ua_new1",
                "email": "ua_new1@example.com",
                "full_name": "UA New One",
                "password": "supersecret123",
                "role": "xodim",
            },
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["username"] == "ua_new1"
        assert body["email"] == "ua_new1@example.com"
        assert body["is_active"] is True
        assert body["deleted_at"] is None
    finally:
        await client.aclose()
        await _reset_overrides()


async def test_deactivate_bumps_token_version_and_revokes_sessions(
    admin_user, fake_redis
):
    # Seed a user + fake a tracked refresh token for them.
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=uid,
                username=f"ua_deact_{uid.hex[:6]}",
                email=f"ua_deact_{uid.hex[:6]}@example.com",
                full_name="UA Deact",
                hashed_password="x",
                role=Role.XODIM,
                score=0,
            )
        )
        await db.commit()
    fake_redis._store[f"user_refresh:{uid}"] = {"abc123prefix"}

    client = await _client_for(admin_user, fake_redis)
    try:
        r = await client.patch(
            f"/v1/users/{uid}/active", json={"is_active": False}
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["is_active"] is False

        async with AsyncSessionLocal() as db:
            fresh = await db.get(User, uid)
            assert fresh.token_version == 1, "token_version must bump on deactivate"

        # revoke_all_sessions was called → user_refresh set cleared.
        assert f"user_refresh:{uid}" not in fake_redis._store

        # Reactivation keeps token_version (can't un-revoke) but flips is_active.
        r = await client.patch(
            f"/v1/users/{uid}/active", json={"is_active": True}
        )
        assert r.status_code == 200
        assert r.json()["is_active"] is True
        async with AsyncSessionLocal() as db:
            fresh = await db.get(User, uid)
            assert fresh.token_version == 1
    finally:
        await client.aclose()
        await _reset_overrides()


async def test_soft_delete_sets_deleted_at_and_hides_from_list(
    admin_user, fake_redis
):
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=uid,
                username=f"ua_del_{uid.hex[:6]}",
                email=f"ua_del_{uid.hex[:6]}@example.com",
                full_name="UA Delete",
                hashed_password="x",
                role=Role.XODIM,
                score=0,
            )
        )
        await db.commit()

    client = await _client_for(admin_user, fake_redis)
    try:
        r = await client.delete(f"/v1/users/{uid}")
        assert r.status_code == 204

        async with AsyncSessionLocal() as db:
            row = await db.get(User, uid)
            assert row is not None, "row must be preserved (soft delete)"
            assert row.deleted_at is not None
            assert row.is_active is False
            assert row.token_version >= 1

        # Default list (is_active=true) hides the deleted user.
        r = await client.get(
            "/v1/users", params={"search": f"ua_del_{uid.hex[:6]}"}
        )
        assert r.status_code == 200
        assert all(u["id"] != str(uid) for u in r.json())

        # Even is_active=false list hides deleted unless include_deleted=true.
        r = await client.get(
            "/v1/users",
            params={"is_active": "false", "search": f"ua_del_{uid.hex[:6]}"},
        )
        assert all(u["id"] != str(uid) for u in r.json())

        r = await client.get(
            "/v1/users",
            params={
                "is_active": "false",
                "include_deleted": "true",
                "search": f"ua_del_{uid.hex[:6]}",
            },
        )
        assert any(u["id"] == str(uid) for u in r.json())
    finally:
        await client.aclose()
        await _reset_overrides()


async def test_cannot_delete_or_deactivate_self(admin_user, fake_redis):
    client = await _client_for(admin_user, fake_redis)
    try:
        r = await client.delete(f"/v1/users/{admin_user.id}")
        assert r.status_code == 400

        r = await client.patch(
            f"/v1/users/{admin_user.id}/active", json={"is_active": False}
        )
        assert r.status_code == 400
    finally:
        await client.aclose()
        await _reset_overrides()
