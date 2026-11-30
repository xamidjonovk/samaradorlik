"""activity_weights seed + login audit emission.

Run inside api container:
    docker compose exec api pytest backend/tests/test_staff_weights.py -v
"""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.shared.db.session import AsyncSessionLocal
from app.domains.staff.models import ActivityWeight

pytestmark = pytest.mark.asyncio


async def test_weights_seeded():
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(ActivityWeight))).scalars().all()
    assert rows, "activity_weights is empty — seed migration did not run"
    by_action = {r.action: r for r in rows}
    assert "login" in by_action
    assert by_action["login"].category == "auth"
    assert "status_changed" in by_action
    assert by_action["status_changed"].category == "task"


async def test_completed_task_outweighs_login():
    """The whole point of weighting: a login is not worth a task action."""
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(ActivityWeight))).scalars().all()
    by_action = {r.action: r.weight for r in rows}
    assert by_action["response_submitted"] > by_action["login"]


async def test_system_generated_actions_not_seeded():
    """*_auto / ai_created must have NO row, so the inner join drops them."""
    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(ActivityWeight.action))).scalars().all()
    for noise in ("flag_delayed_auto", "flag_escalated_auto", "flag_at_risk_unstarted_auto", "ai_created", "auto_created"):
        assert noise not in rows, f"{noise} must not be weighted"
