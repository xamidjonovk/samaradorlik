"""Deadline scheduling for dashboard items — the part that runs without a DB.

Why this is worth pinning: `notify_pending_dashboard_items` reads and rewrites
`cycle_due_at` / `next_notify_at` on every 15-minute sweep. An off-by-one here
does not raise — it silently nags an employee at the wrong hour, or skips a
cycle entirely and lets a report go unfilled with nobody told.

Everything here is a pure function over Asia/Tashkent local time. The
projection queries (approved_tickets, ticket_category_counts, reorder_tickets)
need PostgreSQL — dashboard_items uses JSONB columns, so SQLite cannot stand
in — and are covered by the DB-backed suite once the stack is up.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.domains.dashboard_files import service as svc
from app.domains.dashboard_files.models import DashboardPeriod

TASHKENT = svc.TASHKENT


def local(y, m, d, hh=0, mm=0):
    return datetime(y, m, d, hh, mm, tzinfo=TASHKENT)


def test_default_schedule_is_returned_for_legacy_null_rows():
    """Migrated rows predate deadline_schedule and carry NULL."""
    assert svc.normalized_deadline_schedule(None) == svc.DEFAULT_DEADLINE_SCHEDULE
    assert svc.normalized_deadline_schedule({}) == svc.DEFAULT_DEADLINE_SCHEDULE


def test_explicit_use_default_wins_over_stray_keys():
    got = svc.normalized_deadline_schedule({"use_default": True, "hour": 3})
    assert got == svc.DEFAULT_DEADLINE_SCHEDULE, "use_default must ignore siblings"


def test_partial_schedule_is_completed_from_defaults():
    got = svc.normalized_deadline_schedule({"use_default": False, "hour": 15})
    assert got["hour"] == 15
    assert got["use_default"] is False
    for key in svc.DEFAULT_DEADLINE_SCHEDULE:
        assert key in got, f"{key} must be filled in from the default"


def test_daily_deadline_rolls_to_tomorrow_once_today_has_passed():
    before = svc.next_due_at(DashboardPeriod.DAILY, local(2026, 3, 10, 9, 0).astimezone(timezone.utc))
    after = svc.next_due_at(DashboardPeriod.DAILY, local(2026, 3, 10, 23, 0).astimezone(timezone.utc))
    assert before.astimezone(TASHKENT).date() == local(2026, 3, 10).date()
    assert after.astimezone(TASHKENT).date() == local(2026, 3, 11).date()


def test_next_due_at_is_returned_as_utc():
    due = svc.next_due_at(DashboardPeriod.DAILY, local(2026, 3, 10, 9, 0).astimezone(timezone.utc))
    assert due.tzinfo is not None
    assert due.utcoffset() == timedelta(0), "callers store UTC; local time is a display concern"


@pytest.mark.parametrize("period", list(DashboardPeriod))
def test_every_period_produces_a_future_deadline(period):
    now = local(2026, 3, 10, 12, 0).astimezone(timezone.utc)
    assert svc.next_due_at(period, now) > now


@pytest.mark.parametrize("period", list(DashboardPeriod))
def test_previous_due_at_brackets_the_current_occurrence(period):
    now = local(2026, 3, 10, 12, 0).astimezone(timezone.utc)
    due = svc.next_due_at(period, now)
    start = svc.previous_due_at(period, due, None)
    assert start < due, "the occurrence window must be non-empty"
    assert start <= now < due, "now must fall inside the bracket it belongs to"


def test_first_notify_at_is_the_pre_deadline_nudge_while_it_is_still_ahead():
    due = local(2026, 3, 10, 20, 0).astimezone(timezone.utc)
    now = local(2026, 3, 10, 12, 0).astimezone(timezone.utc)
    assert svc.first_notify_at(due, now) == due - timedelta(hours=1)


def test_first_notify_at_switches_to_the_follow_up_once_the_nudge_is_past():
    """A worker that wakes late must not send 'deadline approaching' after the
    deadline — it schedules the overdue follow-up instead."""
    due = local(2026, 3, 10, 20, 0).astimezone(timezone.utc)
    now = local(2026, 3, 10, 19, 30).astimezone(timezone.utc)
    assert svc.first_notify_at(due, now) == due + timedelta(hours=1)
