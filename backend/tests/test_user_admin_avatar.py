"""Admin-side avatar upload/delete on /users/{user_id}/avatar.

Mirrors the self-service /users/me/avatar rules (type + 5MB limit) but lets a
user with ADMIN_USERS permission manage any user's picture from the admin
user panel. Storage calls are monkeypatched — no MinIO needed.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.domains.users import api as users_api
from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.main import app
from app.domains.users.models import User


pytestmark = pytest.mark.asyncio


def _row(role: Role, tag: str, uid: uuid.UUID) -> User:
    return User(
        id=uid,
        username=f"uav_{tag}_{uid.hex[:6]}",
        email=f"uav_{tag}_{uid.hex[:6]}@example.com",
        full_name="UAV Test User",
        hashed_password="x",
        role=role,
        score=0,
    )


@pytest.fixture
async def seeded():
    """admin (ADMIN_USERS), target user, and a plain user for the 403 case."""
    admin_id, target_id, plain_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(_row(Role.SUPER_ADMIN, "adm", admin_id))
        db.add(_row(Role.XODIM, "tgt", target_id))
        db.add(_row(Role.XODIM, "plain", plain_id))
        await db.commit()

    async with AsyncSessionLocal() as db:
        admin = await db.get(User, admin_id)
        plain = await db.get(User, plain_id)
        yield admin, target_id, plain

    # Rows are uniquely suffixed per test, so a teardown that cannot reach the
    # DB (asyncpg connection bound to a different loop under this pytest-asyncio
    # version) must not fail the test — best-effort cleanup only.
    try:
        async with AsyncSessionLocal() as db:
            await db.execute(
                delete(User).where(
                    User.id.in_([admin_id, target_id, plain_id])
                )
            )
            await db.commit()
    except Exception:
        pass


@pytest.fixture
def fake_storage(monkeypatch):
    """Record put/delete calls instead of hitting MinIO."""
    calls = {"put": [], "delete": []}
    monkeypatch.setattr(
        users_api,
        "put_object",
        lambda key, data, content_type: calls["put"].append((key, len(data))),
    )
    monkeypatch.setattr(
        users_api, "delete_object", lambda key: calls["delete"].append(key)
    )
    return calls


async def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_admin_uploads_and_deletes_target_avatar(seeded, fake_storage):
    admin, target_id, _ = seeded
    client = await _client_for(admin)
    try:
        r = await client.post(
            f"/v1/users/{target_id}/avatar",
            files={"file": ("a.png", b"pngbytes", "image/png")},
        )
        assert r.status_code == 200, r.text
        assert r.json()["avatar_url"] == f"/api/v1/users/{target_id}/avatar"
        assert fake_storage["put"] == [(f"avatars/{target_id}.png", 8)]

        async with AsyncSessionLocal() as db:
            fresh = await db.get(User, target_id)
            assert fresh.avatar_key == f"avatars/{target_id}.png"

        r = await client.delete(f"/v1/users/{target_id}/avatar")
        assert r.status_code == 200, r.text
        assert r.json()["avatar_url"] is None
        assert fake_storage["delete"] == [f"avatars/{target_id}.png"]

        async with AsyncSessionLocal() as db:
            fresh = await db.get(User, target_id)
            assert fresh.avatar_key is None
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_admin_avatar_rejects_bad_type(seeded, fake_storage):
    admin, target_id, _ = seeded
    client = await _client_for(admin)
    try:
        r = await client.post(
            f"/v1/users/{target_id}/avatar",
            files={"file": ("a.gif", b"gifbytes", "image/gif")},
        )
        assert r.status_code == 400, r.text
        assert fake_storage["put"] == []
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_admin_avatar_rejects_oversize(seeded, fake_storage):
    admin, target_id, _ = seeded
    client = await _client_for(admin)
    try:
        big = b"x" * (users_api.AVATAR_MAX_BYTES + 1)
        r = await client.post(
            f"/v1/users/{target_id}/avatar",
            files={"file": ("a.png", big, "image/png")},
        )
        assert r.status_code == 413, r.text
        assert fake_storage["put"] == []
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_non_admin_cannot_upload_for_others(seeded, fake_storage):
    _, target_id, plain = seeded
    client = await _client_for(plain)
    try:
        r = await client.post(
            f"/v1/users/{target_id}/avatar",
            files={"file": ("a.png", b"pngbytes", "image/png")},
        )
        assert r.status_code == 403, r.text
        assert fake_storage["put"] == []
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_admin_avatar_404_for_unknown_user(seeded, fake_storage):
    admin, _, _ = seeded
    client = await _client_for(admin)
    try:
        r = await client.post(
            f"/v1/users/{uuid.uuid4()}/avatar",
            files={"file": ("a.png", b"pngbytes", "image/png")},
        )
        assert r.status_code == 404, r.text
        assert fake_storage["put"] == []
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)
