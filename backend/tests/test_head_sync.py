"""departments.head_id stays in sync with a user's BOLIM_BOSHLIGHI role.

Rules under test (see app/domains/users/head_sync.py):
  - promote to head        -> dept.head_id = user.id
  - promote over existing  -> old head displaced (last-write-wins)
  - demote from head        -> dept.head_id cleared
  - head moves department   -> old dept cleared, new dept set
  - head with no department -> require_dept_for_head raises 400

Run inside api container:
    docker exec hokimiyat_api pytest -v tests/test_head_sync.py
"""
from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import delete

from app.main import app  # noqa: F401  (registers all ORM mappers)
from app.domains.departments.models import Department
from app.domains.users.head_sync import require_dept_for_head, sync_head_for_user
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio


def _u(dept_id, role=Role.XODIM) -> User:
    uid = uuid.uuid4()
    return User(
        id=uid,
        username=f"hs_{uid.hex[:8]}",
        email=f"hs_{uid.hex[:8]}@t.test",
        full_name=f"HS {uid.hex[:4]}",
        hashed_password="x",
        role=role,
        level=5,
        department_id=dept_id,
        score=0,
    )


@pytest.fixture
async def ctx():
    """Two depts, dept A already headed by `old_head`; a spare `user`."""
    a_id, b_id = uuid.uuid4(), uuid.uuid4()
    old_head = _u(a_id, role=Role.BOLIM_BOSHLIGHI)
    user = _u(a_id, role=Role.XODIM)

    async with AsyncSessionLocal() as db:
        db.add_all([
            Department(id=a_id, name=f"HSa_{a_id.hex[:4]}"),
            Department(id=b_id, name=f"HSb_{b_id.hex[:4]}"),
        ])
        await db.flush()
        db.add_all([old_head, user])
        await db.flush()
        (await db.get(Department, a_id)).head_id = old_head.id
        await db.commit()

    ids = {"a": a_id, "b": b_id, "old_head": old_head.id, "user": user.id}
    yield ids

    async with AsyncSessionLocal() as db:
        for did in (a_id, b_id):
            d = await db.get(Department, did)
            if d is not None:
                d.head_id = None
        await db.flush()
        await db.execute(delete(User).where(User.id.in_([old_head.id, user.id])))
        await db.execute(delete(Department).where(Department.id.in_([a_id, b_id])))
        await db.commit()


async def _head_of(db, dept_id):
    return (await db.get(Department, dept_id)).head_id


async def test_promote_over_existing_displaces_old_head(ctx):
    async with AsyncSessionLocal() as db:
        user = await db.get(User, ctx["user"])
        user.role = Role.BOLIM_BOSHLIGHI  # same dept A, which old_head leads
        await sync_head_for_user(db, user)
        await db.commit()
        assert await _head_of(db, ctx["a"]) == ctx["user"]  # displaced


async def test_demote_clears_head(ctx):
    async with AsyncSessionLocal() as db:
        old_head = await db.get(User, ctx["old_head"])
        old_head.role = Role.XODIM
        await sync_head_for_user(db, old_head)
        await db.commit()
        assert await _head_of(db, ctx["a"]) is None


async def test_head_moves_department(ctx):
    async with AsyncSessionLocal() as db:
        old_head = await db.get(User, ctx["old_head"])
        old_head.department_id = ctx["b"]  # still BOLIM_BOSHLIGHI, new dept
        await sync_head_for_user(db, old_head)
        await db.commit()
        assert await _head_of(db, ctx["a"]) is None
        assert await _head_of(db, ctx["b"]) == ctx["old_head"]


async def test_no_dept_head_rejected():
    with pytest.raises(HTTPException) as exc:
        require_dept_for_head(Role.BOLIM_BOSHLIGHI, None)
    assert exc.value.status_code == 400


async def test_non_head_role_with_no_dept_ok():
    require_dept_for_head(Role.XODIM, None)  # must not raise
