"""Admin-driven password reset flow (projects-oycb).

Covers:
- POST /users/{id}/reset-password sets must_change_password, bumps token_version,
  revokes refresh sessions, returns temp password, emits audit event.
- Self-reset rejected (400).
- /auth/login with admin-reset password issues a password_change token, NOT a
  normal access+refresh pair.
- POST /auth/change-password swaps the token for a real session, clears the
  must_change_password flag.
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.domains.auth.deps import get_redis_client
from app.domains.audit.models import AuditLog
from app.domains.users import api as users_router  # noqa: F401 (router import side-effect)
from app.domains.auth.deps import get_current_user
from app.domains.users.models import User
from app.main import app
from app.shared.core.rbac import Role
from app.shared.core.security import hash_password, verify_password
from app.shared.db.session import AsyncSessionLocal


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def fake_redis():
    """Minimal Redis fake — covers sadd/srem/smembers/delete/setex/get/pipeline."""
    store: dict[str, object] = {}

    async def sadd(key, *members):
        cur = store.setdefault(key, set())
        if not isinstance(cur, set):
            cur = set()
            store[key] = cur
        cur.update(members)

    async def srem(key, *members):
        cur = store.get(key)
        if isinstance(cur, set):
            cur.difference_update(members)

    async def smembers(key):
        cur = store.get(key)
        return set(cur) if isinstance(cur, set) else set()

    async def delete_key(*keys):
        for k in keys:
            store.pop(k, None)

    async def setex(key, _ttl, value):
        store[key] = value

    async def get(key):
        v = store.get(key)
        return v if isinstance(v, (str, bytes)) else None

    async def incr(key):
        cur = int(store.get(key, 0) or 0)
        cur += 1
        store[key] = str(cur)
        return cur

    async def expire(_key, _ttl):
        return True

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

    client = MagicMock()
    client.sadd = AsyncMock(side_effect=sadd)
    client.srem = AsyncMock(side_effect=srem)
    client.smembers = AsyncMock(side_effect=smembers)
    client.delete = AsyncMock(side_effect=delete_key)
    client.setex = AsyncMock(side_effect=setex)
    client.get = AsyncMock(side_effect=get)
    client.incr = AsyncMock(side_effect=incr)
    client.expire = AsyncMock(side_effect=expire)
    client.pipeline = lambda: _Pipe()
    client._store = store
    return client


@pytest.fixture
async def admin_user():
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        u = User(
            id=uid,
            username=f"rp_adm_{uid.hex[:6]}",
            email=f"rp_adm_{uid.hex[:6]}@example.com",
            full_name="RP Admin",
            hashed_password="x",
            role=Role.SUPER_ADMIN,
            score=0,
        )
        db.add(u)
        await db.commit()

    async with AsyncSessionLocal() as db:
        yield await db.get(User, uid)

    async with AsyncSessionLocal() as db:
        await db.execute(delete(AuditLog).where(AuditLog.entity_type == "user"))
        await db.execute(delete(User).where(User.email.like("rp_%@example.com")))
        await db.commit()


async def _admin_client(admin: User, redis_client):
    app.dependency_overrides[get_current_user] = lambda: admin
    app.dependency_overrides[get_redis_client] = lambda: redis_client
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _anon_client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _reset_overrides():
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_redis_client, None)


async def test_admin_reset_password_generates_temp_and_flags_user(admin_user, fake_redis):
    """Endpoint returns a temp password, sets the flag, bumps token_version."""
    target_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=target_id,
                username=f"rp_t_{target_id.hex[:6]}",
                email=f"rp_t_{target_id.hex[:6]}@example.com",
                full_name="RP Target",
                hashed_password=hash_password("OldPass1234"),
                role=Role.XODIM,
                score=0,
            )
        )
        await db.commit()
    fake_redis._store[f"user_refresh:{target_id}"] = {"livetokenprefix"}

    client = await _admin_client(admin_user, fake_redis)
    try:
        # Wire audit consumer so AuditLog rows are produced.
        from app.domains.audit import consumer
        consumer.install()

        r = await client.post(f"/v1/users/{target_id}/reset-password", json={})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["must_change_password"] is True
        assert isinstance(body["temp_password"], str)
        assert len(body["temp_password"]) >= 8
        temp_pw = body["temp_password"]

        async with AsyncSessionLocal() as db:
            fresh = await db.get(User, target_id)
            assert fresh.must_change_password is True
            assert fresh.token_version == 1
            assert verify_password(temp_pw, fresh.hashed_password)
            # Refresh tokens revoked.
            assert f"user_refresh:{target_id}" not in fake_redis._store

            # Audit row was written for this reset.
            audit = await db.execute(
                select(AuditLog).where(
                    AuditLog.entity_type == "user",
                    AuditLog.entity_id == str(target_id),
                    AuditLog.action == "password_reset",
                )
            )
            row = audit.scalar_one_or_none()
            assert row is not None
            assert row.user_id == admin_user.id
            assert row.new_data and row.new_data.get("generated") is True
    finally:
        await client.aclose()
        _reset_overrides()


async def test_admin_reset_password_accepts_explicit_temp_password(admin_user, fake_redis):
    """When admin provides an explicit temp password, server uses it verbatim."""
    target_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=target_id,
                username=f"rp_m_{target_id.hex[:6]}",
                email=f"rp_m_{target_id.hex[:6]}@example.com",
                full_name="RP Manual",
                hashed_password=hash_password("OldPass1234"),
                role=Role.XODIM,
                score=0,
            )
        )
        await db.commit()

    client = await _admin_client(admin_user, fake_redis)
    try:
        r = await client.post(
            f"/v1/users/{target_id}/reset-password",
            json={"temp_password": "AdminChose99"},
        )
        assert r.status_code == 200
        assert r.json()["temp_password"] == "AdminChose99"

        async with AsyncSessionLocal() as db:
            fresh = await db.get(User, target_id)
            assert verify_password("AdminChose99", fresh.hashed_password)
    finally:
        await client.aclose()
        _reset_overrides()


async def test_admin_cannot_reset_own_password(admin_user, fake_redis):
    client = await _admin_client(admin_user, fake_redis)
    try:
        r = await client.post(f"/v1/users/{admin_user.id}/reset-password", json={})
        assert r.status_code == 400
    finally:
        await client.aclose()
        _reset_overrides()


async def test_login_with_admin_reset_password_issues_change_token(admin_user, fake_redis):
    """After reset, /auth/login returns must_change_password challenge, not session."""
    target_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=target_id,
                username=f"rp_login_{target_id.hex[:6]}",
                email=f"rp_login_{target_id.hex[:6]}@example.com",
                full_name="RP Login",
                hashed_password=hash_password("TempLoginPw9"),
                role=Role.XODIM,
                must_change_password=True,
                score=0,
            )
        )
        await db.commit()

    # /auth/login spins up its own redis client via _get_redis(); patch the
    # module-level helper so the brute-force counters and pwchange jti go to
    # the same fake we control.
    from app.domains.auth import api as auth_api

    app.dependency_overrides[get_redis_client] = lambda: fake_redis
    original = auth_api._get_redis
    auth_api._get_redis = lambda: fake_redis
    try:
        client = await _anon_client()
        try:
            r = await client.post(
                "/v1/auth/login",
                json={
                    "username": f"rp_login_{target_id.hex[:6]}",
                    "password": "TempLoginPw9",
                },
            )
            assert r.status_code == 200, r.text
            body = r.json()
            assert body.get("must_change_password") is True
            assert "password_change_token" in body
            assert "access_token" not in body
            change_token = body["password_change_token"]

            # /auth/change-password swaps the change token for a real session
            # and clears the flag.
            r = await client.post(
                "/v1/auth/change-password",
                json={"new_password": "BrandNewPw99"},
                headers={"Authorization": f"Bearer {change_token}"},
            )
            assert r.status_code == 200, r.text
            tokens = r.json()
            assert "access_token" in tokens
            assert "refresh_token" in tokens

            async with AsyncSessionLocal() as db:
                fresh = await db.get(User, target_id)
                assert fresh.must_change_password is False
                assert verify_password("BrandNewPw99", fresh.hashed_password)
        finally:
            await client.aclose()
    finally:
        auth_api._get_redis = original
        _reset_overrides()


async def test_change_password_rejects_reusing_temp_password(admin_user, fake_redis):
    """Reusing the temp password must fail at /auth/change-password."""
    target_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=target_id,
                username=f"rp_dup_{target_id.hex[:6]}",
                email=f"rp_dup_{target_id.hex[:6]}@example.com",
                full_name="RP Dup",
                hashed_password=hash_password("KeepMe123Same"),
                role=Role.XODIM,
                must_change_password=True,
                score=0,
            )
        )
        await db.commit()

    from app.domains.auth import api as auth_api

    app.dependency_overrides[get_redis_client] = lambda: fake_redis
    original = auth_api._get_redis
    auth_api._get_redis = lambda: fake_redis
    try:
        client = await _anon_client()
        try:
            r = await client.post(
                "/v1/auth/login",
                json={
                    "username": f"rp_dup_{target_id.hex[:6]}",
                    "password": "KeepMe123Same",
                },
            )
            assert r.status_code == 200
            change_token = r.json()["password_change_token"]

            r = await client.post(
                "/v1/auth/change-password",
                json={"new_password": "KeepMe123Same"},
                headers={"Authorization": f"Bearer {change_token}"},
            )
            assert r.status_code == 400
            assert "differ" in r.json()["detail"].lower()
        finally:
            await client.aclose()
    finally:
        auth_api._get_redis = original
        _reset_overrides()
