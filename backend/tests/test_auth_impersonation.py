"""Admin impersonation: start, guardrails, refresh rotation, stop.

Covers the rules chosen for this feature:
- only SUPER_ADMIN may start an impersonation
- a SUPER_ADMIN target is refused (no lateral move at the top privilege level)
- self-impersonation is refused
- the issued access/refresh pair carries `imp` = acting admin, `sub` = target
- /auth/refresh keeps the `imp` marking across rotation
- /auth/impersonate/stop revokes the impersonated refresh token
- a plain (non-impersonated) refresh token cannot call stop
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.domains.auth.deps import get_current_user
from app.main import app
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.core.security import (
    create_refresh_token,
    decode_token,
    get_impersonator_id,
)
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def fake_redis(monkeypatch):
    """Stand-in for the module-level `_get_redis()` in auth.api — the
    impersonation paths only use setex/sadd/srem/delete/get."""
    kv: dict[str, str] = {}
    sets: dict[str, set[str]] = {}

    async def setex(key, _ttl, value):
        kv[key] = value

    async def get(key):
        return kv.get(key)

    async def delete_key(*keys):
        for k in keys:
            kv.pop(k, None)
            sets.pop(k, None)

    async def sadd(key, *members):
        sets.setdefault(key, set()).update(members)

    async def srem(key, *members):
        if key in sets:
            sets[key].difference_update(members)

    client = MagicMock()
    client.setex = AsyncMock(side_effect=setex)
    client.get = AsyncMock(side_effect=get)
    client.delete = AsyncMock(side_effect=delete_key)
    client.sadd = AsyncMock(side_effect=sadd)
    client.srem = AsyncMock(side_effect=srem)
    client._kv = kv
    client._sets = sets

    from app.domains.auth import api as auth_api

    monkeypatch.setattr(auth_api, "_get_redis", lambda: client)
    return client


async def _seed(role: Role, tag: str) -> User:
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=uid,
                username=f"imp_{tag}_{uid.hex[:6]}",
                email=f"imp_{tag}_{uid.hex[:6]}@example.com",
                full_name=f"Imp {tag}",
                hashed_password="x",
                role=role,
                score=0,
            )
        )
        await db.commit()
    async with AsyncSessionLocal() as db:
        return await db.get(User, uid)


@pytest.fixture
async def seeded():
    """admin (super_admin), target (xodim), other_admin (super_admin)."""
    admin = await _seed(Role.SUPER_ADMIN, "adm")
    target = await _seed(Role.XODIM, "tgt")
    other_admin = await _seed(Role.SUPER_ADMIN, "adm2")
    rahbar = await _seed(Role.RAHBAR, "rah")
    yield admin, target, other_admin, rahbar
    async with AsyncSessionLocal() as db:
        await db.execute(delete(User).where(User.email.like("imp_%@example.com")))
        await db.commit()


def _client_as(user: User | None) -> AsyncClient:
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def _reset():
    app.dependency_overrides.pop(get_current_user, None)


async def test_super_admin_can_impersonate_regular_user(seeded, fake_redis):
    admin, target, _, _ = seeded
    client = _client_as(admin)
    try:
        r = await client.post("/v1/auth/impersonate", json={"user_id": str(target.id)})
        assert r.status_code == 200, r.text
        body = r.json()

        # Session belongs to the target ...
        assert body["user"]["id"] == str(target.id)
        # ... but both tokens name the acting admin.
        assert body["impersonator"]["id"] == str(admin.id)
        assert decode_token(body["access_token"])["sub"] == str(target.id)
        assert get_impersonator_id(body["access_token"]) == str(admin.id)
        assert get_impersonator_id(body["refresh_token"]) == str(admin.id)
    finally:
        await client.aclose()
        _reset()


async def test_cannot_impersonate_super_admin(seeded, fake_redis):
    admin, _, other_admin, _ = seeded
    client = _client_as(admin)
    try:
        r = await client.post(
            "/v1/auth/impersonate", json={"user_id": str(other_admin.id)}
        )
        assert r.status_code == 403, r.text
    finally:
        await client.aclose()
        _reset()


async def test_cannot_impersonate_self(seeded, fake_redis):
    admin, _, _, _ = seeded
    client = _client_as(admin)
    try:
        r = await client.post("/v1/auth/impersonate", json={"user_id": str(admin.id)})
        assert r.status_code == 400, r.text
    finally:
        await client.aclose()
        _reset()


async def test_non_super_admin_cannot_impersonate(seeded, fake_redis):
    """rahbar holds admin:users but must not be able to assume an account."""
    _, target, _, rahbar = seeded
    client = _client_as(rahbar)
    try:
        r = await client.post("/v1/auth/impersonate", json={"user_id": str(target.id)})
        assert r.status_code == 403, r.text
    finally:
        await client.aclose()
        _reset()


async def test_refresh_preserves_impersonation_marking(seeded, fake_redis):
    admin, target, _, _ = seeded
    client = _client_as(admin)
    try:
        started = await client.post(
            "/v1/auth/impersonate", json={"user_id": str(target.id)}
        )
        refresh_token = started.json()["refresh_token"]
    finally:
        await client.aclose()
        _reset()

    # Refresh is unauthenticated (token in body) — no dependency override.
    client = _client_as(None)
    try:
        r = await client.post("/v1/auth/refresh", json={"refresh_token": refresh_token})
        assert r.status_code == 200, r.text
        body = r.json()
        # Rotation must not silently downgrade into a normal session.
        assert get_impersonator_id(body["access_token"]) == str(admin.id)
        assert get_impersonator_id(body["refresh_token"]) == str(admin.id)
        assert body["impersonator"]["id"] == str(admin.id)
        assert body["user"]["id"] == str(target.id)
    finally:
        await client.aclose()


async def test_stop_revokes_impersonated_refresh_token(seeded, fake_redis):
    admin, target, _, _ = seeded
    client = _client_as(admin)
    try:
        started = await client.post(
            "/v1/auth/impersonate", json={"user_id": str(target.id)}
        )
        refresh_token = started.json()["refresh_token"]
    finally:
        await client.aclose()
        _reset()

    assert f"refresh:{refresh_token[:32]}" in fake_redis._kv

    client = _client_as(None)
    try:
        r = await client.post(
            "/v1/auth/impersonate/stop", json={"refresh_token": refresh_token}
        )
        assert r.status_code == 200, r.text
        assert f"refresh:{refresh_token[:32]}" not in fake_redis._kv

        # The revoked token can no longer be rotated.
        again = await client.post(
            "/v1/auth/refresh", json={"refresh_token": refresh_token}
        )
        assert again.status_code == 401
    finally:
        await client.aclose()


async def test_stop_rejects_plain_session_token(seeded, fake_redis):
    """A normal refresh token has no `imp` claim — stop must refuse it rather
    than silently revoking an ordinary session."""
    _, target, _, _ = seeded
    plain, _exp = create_refresh_token(str(target.id))
    client = _client_as(None)
    try:
        r = await client.post("/v1/auth/impersonate/stop", json={"refresh_token": plain})
        assert r.status_code == 401, r.text
    finally:
        await client.aclose()
