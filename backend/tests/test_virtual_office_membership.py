"""Dept-head virtual office spans the full sub-department subtree (v-office).

A department head's office must include members of sub-departments (children,
grandchildren, …), bounded by an optional per-department `office_view_depth`.

Run inside api container:
    docker exec hokimiyat_api pytest -v tests/test_virtual_office_membership.py
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete

from app.main import app  # noqa: F401  (registers all ORM mappers)
from app.domains.departments.models import Department
from app.domains.users.models import User
from app.domains.virtual_office import membership
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio


def _u(level: int, dept_id, role=Role.XODIM) -> User:
    uid = uuid.uuid4()
    return User(
        id=uid,
        username=f"vo_{uid.hex[:8]}",
        email=f"vo_{uid.hex[:8]}@t.test",
        full_name=f"VO {uid.hex[:4]}",
        hashed_password="x",
        role=role,
        level=level,
        department_id=dept_id,
        score=0,
    )


@pytest.fixture
async def tree():
    """root(head L2) → child → grandchild, one extra member at each dept."""
    root_id, child_id, grand_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

    head = _u(2, root_id, role=Role.BOLIM_BOSHLIGHI)
    m_root = _u(5, root_id)
    m_child = _u(5, child_id)
    m_grand = _u(5, grand_id)
    rahbar = _u(1, None, role=Role.RAHBAR)

    async with AsyncSessionLocal() as db:
        # Departments first (head_id FK -> users) but users carry department_id
        # FK -> departments: insert depts without head, then users, then set head.
        db.add_all([
            Department(id=root_id, name=f"VOroot_{root_id.hex[:4]}"),
            Department(id=child_id, name=f"VOchild_{child_id.hex[:4]}", parent_id=root_id),
            Department(id=grand_id, name=f"VOgrand_{grand_id.hex[:4]}", parent_id=child_id),
        ])
        await db.flush()
        db.add_all([head, m_root, m_child, m_grand, rahbar])
        await db.flush()
        (await db.get(Department, root_id)).head_id = head.id
        await db.commit()

    ids = {
        "root": root_id, "child": child_id, "grand": grand_id,
        "head": head.id, "m_root": m_root.id, "m_child": m_child.id,
        "m_grand": m_grand.id, "rahbar": rahbar.id,
    }
    yield ids

    async with AsyncSessionLocal() as db:
        # Drop head_id FK first so users can be deleted, then users, then depts.
        root = await db.get(Department, root_id)
        if root is not None:
            root.head_id = None
        await db.flush()
        await db.execute(delete(User).where(User.id.in_([
            head.id, m_root.id, m_child.id, m_grand.id, rahbar.id,
        ])))
        await db.execute(delete(Department).where(
            Department.id.in_([grand_id, child_id, root_id])
        ))
        await db.commit()


async def _set_depth(dept_id, depth):
    async with AsyncSessionLocal() as db:
        d = await db.get(Department, dept_id)
        d.office_view_depth = depth
        await db.commit()


async def _office_member_ids(owner_id):
    async with AsyncSessionLocal() as db:
        owner = await db.get(User, owner_id)
        office = await membership.get_office(db, owner)
    return {m["id"] for m in office["members"]}


async def test_default_head_sees_full_subtree(tree):
    ids = await _office_member_ids(tree["head"])
    # own + child + grandchild members, not the head itself
    assert str(tree["m_root"]) in ids
    assert str(tree["m_child"]) in ids
    assert str(tree["m_grand"]) in ids
    assert str(tree["head"]) not in ids


async def test_depth_zero_own_dept_only(tree):
    await _set_depth(tree["root"], 0)
    ids = await _office_member_ids(tree["head"])
    assert str(tree["m_root"]) in ids
    assert str(tree["m_child"]) not in ids
    assert str(tree["m_grand"]) not in ids


async def test_depth_one_children_not_grandchildren(tree):
    await _set_depth(tree["root"], 1)
    ids = await _office_member_ids(tree["head"])
    assert str(tree["m_root"]) in ids
    assert str(tree["m_child"]) in ids
    assert str(tree["m_grand"]) not in ids


async def test_rahbar_office_unchanged(tree):
    # Top office = active level-2 users; the dept head qualifies, sub-dept staff do not.
    ids = await _office_member_ids(tree["rahbar"])
    assert str(tree["head"]) in ids
    assert str(tree["m_child"]) not in ids
    assert str(tree["m_grand"]) not in ids


async def test_assignable_members_spans_subtree(tree):
    async with AsyncSessionLocal() as db:
        head = await db.get(User, tree["head"])
        members = await membership.assignable_members(db, head)
    member_ids = {str(m.id) for m in members}
    assert str(tree["m_root"]) in member_ids
    assert str(tree["m_child"]) in member_ids
    assert str(tree["m_grand"]) in member_ids
