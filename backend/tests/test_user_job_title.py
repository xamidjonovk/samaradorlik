"""users.job_title — display-only lavozim nomi set from the admin panel.

Guarantees:
  - admin can set it on create and change/clear it on update
  - a user cannot set it on themselves via /users/me/profile (not whitelisted)
  - it never leaks into the AI executor-selection payload, unlike
    role_description (that is the whole point of the separate field)
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.domains.auth.deps import get_current_user
from app.domains.users.models import User
from app.domains.users.schemas import ProfileSelfUpdate
from app.domains.virtual_office.membership import _member_dict
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.main import app


pytestmark = pytest.mark.asyncio


@pytest.fixture
async def seeded():
    """An admin plus a target user carrying a job_title."""
    admin_id, target_id = uuid.uuid4(), uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=admin_id,
                username=f"ujt_adm_{admin_id.hex[:6]}",
                email=f"ujt_adm_{admin_id.hex[:6]}@example.com",
                full_name="UJT Admin",
                hashed_password="x",
                role=Role.SUPER_ADMIN,
                score=0,
            )
        )
        db.add(
            User(
                id=target_id,
                username=f"ujt_tgt_{target_id.hex[:6]}",
                email=f"ujt_tgt_{target_id.hex[:6]}@example.com",
                full_name="UJT Target",
                hashed_password="x",
                role=Role.XODIM,
                score=0,
                role_description="Hujjatlar bilan ishlaydi",
                job_title="Bosh mutaxassis",
            )
        )
        await db.commit()

    async with AsyncSessionLocal() as db:
        admin = await db.get(User, admin_id)
        target = await db.get(User, target_id)
        yield admin, target

    try:
        async with AsyncSessionLocal() as db:
            await db.execute(delete(User).where(User.id.in_([admin_id, target_id])))
            await db.commit()
    except Exception:
        pass


def _client_for(user: User) -> AsyncClient:
    app.dependency_overrides[get_current_user] = lambda: user
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_admin_creates_user_with_job_title(seeded):
    admin, _ = seeded
    client = _client_for(admin)
    try:
        uname = f"ujt_new_{uuid.uuid4().hex[:6]}"
        r = await client.post(
            "/v1/users",
            json={
                "username": uname,
                "email": f"{uname}@example.com",
                "full_name": "UJT New",
                "password": "supersecret123",
                "role": "xodim",
                "role_description": "Yangi xodim mas'uliyati",
                "job_title": "  Yetakchi mutaxassis  ",
            },
        )
        assert r.status_code == 201, r.text
        assert r.json()["job_title"] == "Yetakchi mutaxassis"

        async with AsyncSessionLocal() as db:
            await db.execute(delete(User).where(User.username == uname))
            await db.commit()
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_admin_updates_and_clears_job_title(seeded):
    admin, target = seeded
    client = _client_for(admin)
    try:
        r = await client.patch(
            f"/v1/users/{target.id}", json={"job_title": "Bo'lim mudiri"}
        )
        assert r.status_code == 200, r.text
        assert r.json()["job_title"] == "Bo'lim mudiri"

        # Explicit null clears it; role_description must survive untouched.
        r = await client.patch(f"/v1/users/{target.id}", json={"job_title": None})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["job_title"] is None
        assert body["role_description"] == "Hujjatlar bilan ishlaydi"
    finally:
        await client.aclose()
        app.dependency_overrides.pop(get_current_user, None)


async def test_user_cannot_set_own_job_title():
    """It is admin-owned. The ProfileSelfUpdate whitelist IS the enforcement —
    same mechanism that keeps role/level/department_id out of self-service — so
    a posted job_title is dropped before it can ever reach the ORM row."""
    body = ProfileSelfUpdate.model_validate(
        {"job_title": "Direktor", "full_name": "UJT Target"}
    )
    assert "job_title" not in body.model_dump(exclude_unset=True)
    assert not hasattr(body, "job_title")


async def test_job_title_absent_from_ai_member_payload(seeded):
    """The VO member dict feeds the Gemini prompt / assignee matching. Role
    descriptions belong there; job_title must never be injectable that way."""
    _, target = seeded
    member = _member_dict(target, "Test bo'lim")
    assert "job_title" not in member
    assert member["role_description"] == "Hujjatlar bilan ishlaydi"
    assert "Bosh mutaxassis" not in str(member)
