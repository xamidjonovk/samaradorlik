"""Task-flow review gate: non-manual creation paths keep the allowed assignee
subset and flag the rest for a REVIEWER instead of hard-failing.

Covers the shared helpers in taskflow.service that every bypass path now calls:
  - split_assignees: (allowed, rejected) partition per the assigner's policy
  - find_reviewers:  REVIEWER-role users scoped to the creator's dept subtree
  - flag_task_for_review: sets needs_review + review_reason and notifies

Run inside api container:
    docker exec hokimiyat_api pytest -v tests/test_taskflow_review_flow.py
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete

from app.main import app  # noqa: F401  (registers all ORM mappers)
from app.domains.departments.models import Department
from app.domains.taskflow import service as flow
from app.domains.taskflow.models import TaskFlowRule
from app.domains.tasks.models import Task, TaskStatus, TaskType, TaskPriority
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.shared.notifications import publisher

pytestmark = pytest.mark.asyncio


def _u(level: int, dept_id, role=Role.XODIM) -> User:
    uid = uuid.uuid4()
    return User(
        id=uid,
        username=f"rf_{uid.hex[:8]}",
        email=f"rf_{uid.hex[:8]}@t.test",
        full_name=f"RF {uid.hex[:4]}",
        hashed_password="x",
        role=role,
        level=level,
        department_id=dept_id,
        score=0,
    )


@pytest.fixture
async def env():
    """root(head L2) → child. Head may assign only its own subtree (level 4-9).
    A member in an unrelated dept is out-of-policy. One REVIEWER in the subtree.
    """
    root_id, child_id, other_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

    head = _u(2, root_id, role=Role.BOLIM_BOSHLIGHI)
    m_child = _u(5, child_id)                     # in subtree → allowed
    m_other = _u(5, other_id)                     # unrelated dept → rejected
    reviewer = _u(3, child_id, role=Role.REVIEWER)  # in subtree
    rule_id = uuid.uuid4()

    async with AsyncSessionLocal() as db:
        db.add_all([
            Department(id=root_id, name=f"RFroot_{root_id.hex[:4]}"),
            Department(id=child_id, name=f"RFchild_{child_id.hex[:4]}", parent_id=root_id),
            Department(id=other_id, name=f"RFother_{other_id.hex[:4]}"),
        ])
        await db.flush()
        db.add_all([head, m_child, m_other, reviewer])
        await db.flush()
        db.add(TaskFlowRule(
            id=rule_id,
            name="rf-head-subtree",
            scope_role=Role.BOLIM_BOSHLIGHI,
            scope_department_id=None,
            min_level=4,
            max_level=9,
            allow_cross_dept=False,
            allow_assign_creator=False,
            enabled=True,
            priority=100,
        ))
        await db.commit()

    ids = {
        "root": root_id, "child": child_id, "other": other_id,
        "head": head.id, "m_child": m_child.id, "m_other": m_other.id,
        "reviewer": reviewer.id, "rule": rule_id,
    }
    yield ids

    async with AsyncSessionLocal() as db:
        await db.execute(delete(TaskFlowRule).where(TaskFlowRule.id == rule_id))
        await db.execute(delete(User).where(User.id.in_([
            head.id, m_child.id, m_other.id, reviewer.id,
        ])))
        await db.execute(delete(Department).where(
            Department.id.in_([child_id, other_id, root_id])
        ))
        await db.commit()


async def test_split_partitions_allowed_and_rejected(env):
    async with AsyncSessionLocal() as db:
        head = await db.get(User, env["head"])
        allowed, rejected = await flow.split_assignees(
            db, head, [env["m_child"], env["m_other"]]
        )
    assert allowed == [env["m_child"]]
    assert rejected == [env["m_other"]]


async def test_split_dedups_and_preserves_order(env):
    async with AsyncSessionLocal() as db:
        head = await db.get(User, env["head"])
        allowed, rejected = await flow.split_assignees(
            db, head, [env["m_other"], env["m_child"], env["m_child"]]
        )
    assert allowed == [env["m_child"]]
    assert rejected == [env["m_other"]]


async def test_find_reviewers_scoped_to_subtree(env):
    async with AsyncSessionLocal() as db:
        head = await db.get(User, env["head"])
        reviewers = await flow.find_reviewers(db, head)
    assert env["reviewer"] in {r.id for r in reviewers}


async def test_flag_sets_flag_and_notifies(env):
    captured = []

    async def _spy(db, event):
        captured.append(event)

    publisher.register_handler(_spy)
    try:
        async with AsyncSessionLocal() as db:
            head = await db.get(User, env["head"])
            task = Task(
                title="rf-flag",
                type=TaskType.SIMPLE,
                priority=TaskPriority.MEDIUM,
                creator_id=head.id,
                department_id=env["root"],
                status=TaskStatus.CREATED,
            )
            db.add(task)
            await db.flush()
            await flow.flag_task_for_review(
                db, task, creator=head,
                rejected_ids=[env["m_other"]], context="test",
            )
            assert task.needs_review is True
            assert str(env["m_other"]) in (task.review_reason or "")
            await db.rollback()
    finally:
        publisher.reset_handlers()

    notified = {e.user_id for e in captured}
    assert env["head"] in notified       # creator notified
    assert env["reviewer"] in notified   # scoped reviewer notified
    assert all(e.notif_type == "task_needs_review" for e in captured)
