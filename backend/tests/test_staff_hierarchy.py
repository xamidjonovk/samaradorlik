"""Department + reporting-line hierarchy assembly.

Run inside api container:
    docker compose exec api pytest backend/tests/test_staff_hierarchy.py -v
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete

from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
# Importing app.main (not directly used) registers every domain's ORM models
# with SQLAlchemy's declarative class registry before Department/User mappers
# configure. Same pattern as test_staff_service.py / test_staff_manager.py.
from app.main import app as _app  # noqa: F401
from app.domains.departments.models import Department
from app.domains.users.models import User
from app.domains.staff.service import build_hierarchy

pytestmark = pytest.mark.asyncio


@pytest.fixture
async def org():
    """One dept, two independent heads, one report under the first head,
    plus a sub-department that has its own head so it legitimately survives
    pruning, and a separate empty leaf department that should be pruned out.
    """
    dept_id, child_id, empty_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    head_a, head_b, report_a, admin_id, child_head = (uuid.uuid4() for _ in range(5))

    async with AsyncSessionLocal() as db:
        try:
            db.add_all([
                Department(id=dept_id, name=f"SH_A_{dept_id.hex[:4]}", code=f"HA{dept_id.hex[:4]}"),
                Department(id=child_id, name=f"SH_C_{child_id.hex[:4]}", code=f"HC{child_id.hex[:4]}", parent_id=dept_id),
                Department(id=empty_id, name=f"SH_E_{empty_id.hex[:4]}", code=f"HE{empty_id.hex[:4]}"),
            ])
            await db.flush()
            db.add_all([
                User(id=head_a, username=f"sh_a_{head_a.hex[:6]}", email=f"sh_a_{head_a.hex[:6]}@t.test",
                     full_name="Head A", hashed_password="x",
                     role=Role.XODIM, department_id=dept_id, job_title="Sektor rahbari"),
                User(id=head_b, username=f"sh_b_{head_b.hex[:6]}", email=f"sh_b_{head_b.hex[:6]}@t.test",
                     full_name="Head B", hashed_password="x",
                     role=Role.XODIM, department_id=dept_id),
                User(id=report_a, username=f"sh_r_{report_a.hex[:6]}", email=f"sh_r_{report_a.hex[:6]}@t.test",
                     full_name="Report A", hashed_password="x",
                     role=Role.XODIM, department_id=dept_id, manager_id=head_a),
                User(id=admin_id, username=f"sh_ad_{admin_id.hex[:6]}", email=f"sh_ad_{admin_id.hex[:6]}@t.test",
                     full_name="Admin", hashed_password="x",
                     role=Role.SUPER_ADMIN, department_id=dept_id),
                # manager_id=None so this is a dept-level head of child_id — the
                # sub-department needs at least one visible person to legitimately
                # survive build_hierarchy's prune() step.
                User(id=child_head, username=f"sh_ch_{child_head.hex[:6]}", email=f"sh_ch_{child_head.hex[:6]}@t.test",
                     full_name="Child Head", hashed_password="x",
                     role=Role.XODIM, department_id=child_id),
            ])
            await db.commit()

            yield {"dept": dept_id, "child": child_id, "empty": empty_id,
                   "head_a": head_a, "head_b": head_b, "report_a": report_a,
                   "admin": admin_id, "child_head": child_head}
        finally:
            async with AsyncSessionLocal() as cleanup_db:
                ids = [head_a, head_b, report_a, admin_id, child_head]
                await cleanup_db.execute(delete(User).where(User.id.in_(ids)))
                await cleanup_db.execute(delete(Department).where(Department.id.in_([child_id, dept_id, empty_id])))
                await cleanup_db.commit()


async def test_multiple_heads_in_one_department(org):
    """manager_id IS NULL means dept-level head; several are allowed."""
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, org["admin"])
        tree = await build_hierarchy(db, admin)

    node = next(n for r in tree.roots for n in [r] + r.children if n.id == org["dept"])
    head_ids = {h.id for h in node.heads}
    assert org["head_a"] in head_ids
    assert org["head_b"] in head_ids
    assert org["report_a"] not in head_ids, "a user with a manager is not a dept-level head"


async def test_reports_nest_under_their_head(org):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, org["admin"])
        tree = await build_hierarchy(db, admin)

    node = next(n for r in tree.roots for n in [r] + r.children if n.id == org["dept"])
    head = next(h for h in node.heads if h.id == org["head_a"])
    assert [r.id for r in head.reports] == [org["report_a"]]


async def test_sub_departments_nest_as_children(org):
    """A sub-department with visible people nests under its parent's children."""
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, org["admin"])
        tree = await build_hierarchy(db, admin)

    node = next(n for r in tree.roots for n in [r] + r.children if n.id == org["dept"])
    assert org["child"] in {c.id for c in node.children}


async def test_empty_department_is_pruned(org):
    """A department with no visible people anywhere beneath it is dropped
    entirely — it must not appear as a root or as anyone's child."""
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, org["admin"])
        tree = await build_hierarchy(db, admin)

    all_ids = set()
    stack = list(tree.roots)
    while stack:
        n = stack.pop()
        all_ids.add(n.id)
        stack.extend(n.children)
    assert org["empty"] not in all_ids


async def test_scope_label_reflects_viewer(org):
    async with AsyncSessionLocal() as db:
        admin = await db.get(User, org["admin"])
        assert (await build_hierarchy(db, admin)).scope == "all"
        worker = await db.get(User, org["report_a"])
        assert (await build_hierarchy(db, worker)).scope == "department"
