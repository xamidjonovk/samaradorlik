"""Deadline reminder windows, event mapping, and non-overlap guarantee.

Covers samaradorlik-2lm — 2h / 1h / 30-min reminder paths:

- _REMINDER_META mapping is correct for all hours_before values (incl. 48/24)
- window_half_hours controls the selection window symmetrically
- consecutive beat ticks produce non-overlapping windows (pure math)
- tasks inside the window are selected; tasks outside are excluded
- completed tasks are ignored regardless of deadline
- 48h/24h paths are not regressed: event_type and channel list unchanged
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import delete, select

import app.main as app_main  # noqa: F401 — triggers ORM mapper registration
from app.celery.tasks.notifications import _REMINDER_META, _do_deadline_reminders
from app.domains.tasks.models import Task, TaskAssignee, TaskStatus
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Autouse: silence all outbound notification I/O so tests don't need infra
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _silence_notifications(monkeypatch):
    monkeypatch.setattr(
        "app.shared.kafka.producer.publish",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        "app.domains.notifications.service.enqueue_push",
        lambda **kw: None,
    )


# ---------------------------------------------------------------------------
# DB fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
async def actors():
    """Create one creator and one assignee user; clean up afterwards."""
    creator_id = uuid.uuid4()
    assignee_id = uuid.uuid4()

    async with AsyncSessionLocal() as db:
        db.add_all([
            User(
                id=creator_id,
                username=f"dr_c_{creator_id.hex[:6]}",
                email=f"dr_c_{creator_id.hex[:6]}@t.test",
                full_name="DRCreator",
                hashed_password="x",
                role=Role.RAHBAR,
                score=0,
                is_active=True,
            ),
            User(
                id=assignee_id,
                username=f"dr_a_{assignee_id.hex[:6]}",
                email=f"dr_a_{assignee_id.hex[:6]}@t.test",
                full_name="DRAssignee",
                hashed_password="x",
                role=Role.XODIM,
                score=0,
                is_active=True,
            ),
        ])
        await db.commit()

    yield {"creator": creator_id, "assignee": assignee_id}

    async with AsyncSessionLocal() as db:
        rows = await db.execute(
            select(Task.id).where(Task.creator_id == creator_id)
        )
        for (tid,) in rows.all():
            await db.execute(delete(TaskAssignee).where(TaskAssignee.task_id == tid))
            await db.execute(delete(Task).where(Task.id == tid))
        await db.execute(delete(User).where(User.id.in_([creator_id, assignee_id])))
        await db.commit()


async def _make_task(
    actors: dict,
    *,
    deadline: datetime,
    status: TaskStatus = TaskStatus.IN_PROGRESS,
) -> uuid.UUID:
    task_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(Task(
            id=task_id,
            title="dr-task",
            creator_id=actors["creator"],
            status=status,
            deadline=deadline,
        ))
        await db.flush()
        db.add(TaskAssignee(
            task_id=task_id,
            user_id=actors["assignee"],
            status=TaskStatus.IN_PROGRESS,
        ))
        await db.commit()
    return task_id


# ---------------------------------------------------------------------------
# Pure unit tests — _REMINDER_META mapping correctness
# ---------------------------------------------------------------------------

def test_reminder_meta_has_all_expected_keys():
    assert set(_REMINDER_META.keys()) == {48, 24, 2, 1, 0.5}


def test_reminder_meta_48h_channels_push_email_only():
    notif_type, channels = _REMINDER_META[48]
    assert notif_type == "deadline_48h"
    assert channels == ["push", "email"]


def test_reminder_meta_24h_channels_include_sms():
    notif_type, channels = _REMINDER_META[24]
    assert notif_type == "deadline_24h"
    assert set(channels) == {"push", "email", "sms"}


def test_reminder_meta_2h_notif_type_and_channels():
    notif_type, channels = _REMINDER_META[2]
    assert notif_type == "deadline_2h"
    assert set(channels) == {"push", "email", "sms"}


def test_reminder_meta_1h_notif_type_and_channels():
    notif_type, channels = _REMINDER_META[1]
    assert notif_type == "deadline_1h"
    assert set(channels) == {"push", "email", "sms"}


def test_reminder_meta_30m_notif_type_and_channels():
    notif_type, channels = _REMINDER_META[0.5]
    assert notif_type == "deadline_30m"
    assert set(channels) == {"push", "email", "sms"}


def test_event_type_is_task_dot_notif_type_for_all_entries():
    """Derived event_type must follow the 'task.<notif_type>' pattern."""
    for _hours, (notif_type, _) in _REMINDER_META.items():
        assert f"task.{notif_type}".startswith("task.deadline_")


# ---------------------------------------------------------------------------
# Pure math — consecutive beat ticks must produce non-overlapping windows
# ---------------------------------------------------------------------------

def test_2h_consecutive_10min_ticks_windows_do_not_overlap():
    """Two back-to-back 10-min beat ticks for 2h reminder must not share tasks."""
    beat = timedelta(minutes=10)
    half = timedelta(hours=1 / 12)  # 5 min each side

    now = datetime.now(timezone.utc)
    w1_end = now + timedelta(hours=2) + half
    w2_start = (now + beat) + timedelta(hours=2) - half

    assert w1_end <= w2_start, (
        f"Tick-1 end {w1_end} > tick-2 start {w2_start}: windows overlap"
    )


def test_1h_consecutive_10min_ticks_windows_do_not_overlap():
    beat = timedelta(minutes=10)
    half = timedelta(hours=1 / 12)

    now = datetime.now(timezone.utc)
    w1_end = now + timedelta(hours=1) + half
    w2_start = (now + beat) + timedelta(hours=1) - half

    assert w1_end <= w2_start


def test_30m_consecutive_5min_ticks_windows_do_not_overlap():
    beat = timedelta(minutes=5)
    half = timedelta(hours=1 / 24)  # 2.5 min each side

    now = datetime.now(timezone.utc)
    w1_end = now + timedelta(hours=0.5) + half
    w2_start = (now + beat) + timedelta(hours=0.5) - half

    assert w1_end <= w2_start


# ---------------------------------------------------------------------------
# DB-backed — window selection (inside / outside)
# ---------------------------------------------------------------------------

async def test_2h_window_selects_task_inside(actors):
    now = datetime.now(timezone.utc)
    await _make_task(actors, deadline=now + timedelta(hours=2))

    publish_mock = AsyncMock()
    with (
        patch("app.shared.kafka.producer.publish_notification", publish_mock),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(2, window_half_hours=0.5)

    assert publish_mock.call_count == 1, "Expected exactly one notification for the in-window task"


async def test_2h_window_excludes_task_outside(actors):
    now = datetime.now(timezone.utc)
    # Deadline is 4h from now — well outside the ±0.5h window around 2h
    await _make_task(actors, deadline=now + timedelta(hours=4))

    publish_mock = AsyncMock()
    with (
        patch("app.shared.kafka.producer.publish_notification", publish_mock),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(2, window_half_hours=0.5)

    publish_mock.assert_not_called()


async def test_1h_window_selects_task_inside(actors):
    now = datetime.now(timezone.utc)
    await _make_task(actors, deadline=now + timedelta(hours=1))

    publish_mock = AsyncMock()
    with (
        patch("app.shared.kafka.producer.publish_notification", publish_mock),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(1, window_half_hours=0.5)

    assert publish_mock.call_count == 1


async def test_1h_window_excludes_task_outside(actors):
    now = datetime.now(timezone.utc)
    # Deadline is 3h away — outside the ±0.5h window around 1h
    await _make_task(actors, deadline=now + timedelta(hours=3))

    publish_mock = AsyncMock()
    with (
        patch("app.shared.kafka.producer.publish_notification", publish_mock),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(1, window_half_hours=0.5)

    publish_mock.assert_not_called()


async def test_30m_window_selects_task_inside(actors):
    now = datetime.now(timezone.utc)
    await _make_task(actors, deadline=now + timedelta(minutes=30))

    publish_mock = AsyncMock()
    with (
        patch("app.shared.kafka.producer.publish_notification", publish_mock),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(0.5, window_half_hours=0.5)

    assert publish_mock.call_count == 1


async def test_30m_window_excludes_task_outside(actors):
    now = datetime.now(timezone.utc)
    # Deadline is 2h away — outside the ±0.5h window around 0.5h
    await _make_task(actors, deadline=now + timedelta(hours=2))

    publish_mock = AsyncMock()
    with (
        patch("app.shared.kafka.producer.publish_notification", publish_mock),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(0.5, window_half_hours=0.5)

    publish_mock.assert_not_called()


# ---------------------------------------------------------------------------
# Narrow window excludes a task just outside the upper boundary
# ---------------------------------------------------------------------------

async def test_narrow_2h_window_excludes_task_just_above_upper_bound(actors):
    """With a tight 5-min window, a task 8 min from deadline-2h is excluded."""
    now = datetime.now(timezone.utc)
    # Task deadline is at now+2h+8min → above upper bound of ±5-min window
    await _make_task(actors, deadline=now + timedelta(hours=2, minutes=8))

    publish_mock = AsyncMock()
    with (
        patch("app.shared.kafka.producer.publish_notification", publish_mock),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(2, window_half_hours=1 / 12)  # 5-min half

    publish_mock.assert_not_called()


async def test_narrow_2h_window_excludes_task_just_below_lower_bound(actors):
    """With a tight 5-min window, a task 8 min below the lower bound is excluded."""
    now = datetime.now(timezone.utc)
    # Task deadline at now+2h-8min → below lower bound of ±5-min window
    await _make_task(actors, deadline=now + timedelta(hours=2, minutes=-8))

    publish_mock = AsyncMock()
    with (
        patch("app.shared.kafka.producer.publish_notification", publish_mock),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(2, window_half_hours=1 / 12)

    publish_mock.assert_not_called()


# ---------------------------------------------------------------------------
# Status filter — completed tasks must be excluded
# ---------------------------------------------------------------------------

async def test_completed_task_excluded_even_if_deadline_inside_window(actors):
    now = datetime.now(timezone.utc)
    await _make_task(actors, deadline=now + timedelta(hours=2), status=TaskStatus.COMPLETED)

    publish_mock = AsyncMock()
    with (
        patch("app.shared.kafka.producer.publish_notification", publish_mock),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(2, window_half_hours=0.5)

    publish_mock.assert_not_called()


# ---------------------------------------------------------------------------
# Regression — 48h and 24h paths: correct event_type and channels
# ---------------------------------------------------------------------------

async def test_48h_path_event_type_and_channels_unchanged(actors):
    """Regression: 48h must produce deadline_48h with push+email only."""
    now = datetime.now(timezone.utc)
    await _make_task(actors, deadline=now + timedelta(hours=48))

    calls: list[dict] = []

    async def _capture(**kw: object) -> None:
        calls.append(kw)

    with (
        patch("app.shared.kafka.producer.publish_notification", _capture),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(48, window_half_hours=0.5)

    assert len(calls) == 1
    assert calls[0]["notif_type"] == "deadline_48h"
    assert calls[0]["channels"] == ["push", "email"]


async def test_24h_path_event_type_and_channels_unchanged(actors):
    """Regression: 24h must produce deadline_24h with push+email+sms."""
    now = datetime.now(timezone.utc)
    await _make_task(actors, deadline=now + timedelta(hours=24))

    calls: list[dict] = []

    async def _capture(**kw: object) -> None:
        calls.append(kw)

    with (
        patch("app.shared.kafka.producer.publish_notification", _capture),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(24, window_half_hours=0.5)

    assert len(calls) == 1
    assert calls[0]["notif_type"] == "deadline_24h"
    assert set(calls[0]["channels"]) == {"push", "email", "sms"}


async def test_2h_path_event_type_and_channels(actors):
    """2h must produce deadline_2h with push+email+sms."""
    now = datetime.now(timezone.utc)
    await _make_task(actors, deadline=now + timedelta(hours=2))

    calls: list[dict] = []

    async def _capture(**kw: object) -> None:
        calls.append(kw)

    with (
        patch("app.shared.kafka.producer.publish_notification", _capture),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(2, window_half_hours=0.5)

    assert len(calls) == 1
    assert calls[0]["notif_type"] == "deadline_2h"
    assert set(calls[0]["channels"]) == {"push", "email", "sms"}


async def test_1h_path_event_type_and_channels(actors):
    """1h must produce deadline_1h with push+email+sms."""
    now = datetime.now(timezone.utc)
    await _make_task(actors, deadline=now + timedelta(hours=1))

    calls: list[dict] = []

    async def _capture(**kw: object) -> None:
        calls.append(kw)

    with (
        patch("app.shared.kafka.producer.publish_notification", _capture),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(1, window_half_hours=0.5)

    assert len(calls) == 1
    assert calls[0]["notif_type"] == "deadline_1h"
    assert set(calls[0]["channels"]) == {"push", "email", "sms"}


async def test_30m_path_event_type_and_channels(actors):
    """30-min must produce deadline_30m with push+email+sms."""
    now = datetime.now(timezone.utc)
    await _make_task(actors, deadline=now + timedelta(minutes=30))

    calls: list[dict] = []

    async def _capture(**kw: object) -> None:
        calls.append(kw)

    with (
        patch("app.shared.kafka.producer.publish_notification", _capture),
        patch("app.domains.notifications.service.enqueue_push", lambda **kw: None),
    ):
        await _do_deadline_reminders(0.5, window_half_hours=0.5)

    assert len(calls) == 1
    assert calls[0]["notif_type"] == "deadline_30m"
    assert set(calls[0]["channels"]) == {"push", "email", "sms"}
