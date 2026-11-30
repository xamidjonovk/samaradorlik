"""Majlis — timezone boundaries, reminder arming, delivery-status mapping.

Run inside the api container:
    docker exec asliddin_api pytest -v tests/test_majlis_time_and_reminders.py

These are pure-logic tests: no database, no Telegram, no event loop needed for
most of them. That is deliberate — the parts of this feature that break
silently in production are the day boundary and the "did we already send it"
rule, and both are decidable without infrastructure.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from app.domains.majlis.models import REMINDER_LEAD_HOURS, NoticeStatus
from app.domains.majlis.schemas import MajlisCreate, MajlisUpdate
from app.domains.majlis.service import (
    _status_from_result,
    day_bounds_utc,
    format_uz,
    month_bounds_utc,
    should_skip_reminder,
    to_tashkent,
)

TASHKENT_OFFSET = timedelta(hours=5)


# ---------------------------------------------------------------------------
# Day / month boundaries — Asia/Tashkent, not UTC
# ---------------------------------------------------------------------------

def test_day_bounds_are_tashkent_midnight_not_utc_midnight():
    start, end = day_bounds_utc(date(2026, 8, 3))

    # 2026-08-03 00:00 +05:00 == 2026-08-02 19:00 UTC
    assert start == datetime(2026, 8, 2, 19, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 8, 3, 19, 0, tzinfo=timezone.utc)
    assert end - start == timedelta(days=1)


def test_meeting_just_after_local_midnight_belongs_to_the_new_day():
    """The bug this guards: a 00:30 Tashkent meeting is still 19:30 UTC the
    day before. Computing the day in UTC would file it under yesterday."""
    start, end = day_bounds_utc(date(2026, 8, 3))
    local_00_30 = datetime(2026, 8, 2, 19, 30, tzinfo=timezone.utc)  # 00:30 +05

    assert start <= local_00_30 < end
    assert to_tashkent(local_00_30).date() == date(2026, 8, 3)


def test_meeting_at_local_2330_does_not_leak_into_tomorrow():
    start, end = day_bounds_utc(date(2026, 8, 3))
    local_23_30 = datetime(2026, 8, 3, 18, 30, tzinfo=timezone.utc)  # 23:30 +05

    assert start <= local_23_30 < end


def test_month_bounds_cover_exactly_one_tashkent_month():
    start, end = month_bounds_utc(2026, 8)

    assert start == datetime(2026, 7, 31, 19, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 8, 31, 19, 0, tzinfo=timezone.utc)


def test_month_bounds_roll_over_december():
    start, end = month_bounds_utc(2026, 12)

    assert start == datetime(2026, 11, 30, 19, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 12, 31, 19, 0, tzinfo=timezone.utc)


def test_format_uz_renders_tashkent_wall_time():
    # 10:30 UTC == 15:30 Tashkent
    assert format_uz(datetime(2026, 8, 3, 10, 30, tzinfo=timezone.utc)) == (
        "3-avgust 2026, 15:30"
    )


# ---------------------------------------------------------------------------
# Reminder window
# ---------------------------------------------------------------------------

def test_meeting_created_inside_the_lead_window_skips_the_reminder():
    now = datetime(2026, 8, 3, 9, 0, tzinfo=timezone.utc)
    starts_in_one_hour = now + timedelta(hours=1)

    assert should_skip_reminder(starts_in_one_hour, at=now) is True


def test_meeting_further_out_than_the_lead_window_still_gets_a_reminder():
    now = datetime(2026, 8, 3, 9, 0, tzinfo=timezone.utc)
    starts_in_three_hours = now + timedelta(hours=3)

    assert should_skip_reminder(starts_in_three_hours, at=now) is False


def test_lead_window_boundary_is_inclusive():
    """Exactly REMINDER_LEAD_HOURS away counts as inside the window: the sweep
    would fire immediately, which is the duplicate we are avoiding."""
    now = datetime(2026, 8, 3, 9, 0, tzinfo=timezone.utc)
    exactly_at_lead = now + timedelta(hours=REMINDER_LEAD_HOURS)

    assert should_skip_reminder(exactly_at_lead, at=now) is True


# ---------------------------------------------------------------------------
# Telegram result → stored status
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "result,expected",
    [
        ({"skipped": False, "sent": True}, NoticeStatus.SENT.value),
        ({"skipped": True, "reason": "not_linked"}, NoticeStatus.NOT_LINKED.value),
        ({"skipped": True, "reason": "quiet_hours"}, NoticeStatus.QUIET_HOURS.value),
        ({"skipped": True, "reason": "user_muted"}, NoticeStatus.USER_MUTED.value),
        (
            {"skipped": True, "reason": "policy_disabled"},
            NoticeStatus.POLICY_DISABLED.value,
        ),
        (
            {"skipped": True, "reason": "telegram_not_configured"},
            NoticeStatus.FAILED.value,  # unknown reason degrades to failed
        ),
        ({"skipped": False, "sent": False, "error": "boom"}, NoticeStatus.FAILED.value),
    ],
)
def test_status_mapping(result, expected):
    status, _error = _status_from_result(result)
    assert status == expected


def test_failed_send_carries_the_error_text():
    _status, error = _status_from_result(
        {"skipped": False, "sent": False, "error": "connection reset"}
    )
    assert error == "connection reset"


# ---------------------------------------------------------------------------
# Schema — local wall time in, UTC out
# ---------------------------------------------------------------------------

def test_create_converts_tashkent_wall_time_to_utc():
    payload = MajlisCreate(
        title="  Haftalik yig'ilish  ",
        starts_at_local=datetime(2026, 8, 3, 15, 30),
        participant_ids=[],
    )

    assert payload.title == "Haftalik yig'ilish"  # trimmed
    assert payload.starts_at_utc() == datetime(2026, 8, 3, 10, 30, tzinfo=timezone.utc)


def test_create_rejects_a_blank_title():
    with pytest.raises(ValueError):
        MajlisCreate(title="   ", starts_at_local=datetime(2026, 8, 3, 15, 30))


def test_create_deduplicates_participants_preserving_order():
    a, b = uuid.uuid4(), uuid.uuid4()
    payload = MajlisCreate(
        title="Majlis",
        starts_at_local=datetime(2026, 8, 3, 15, 30),
        participant_ids=[a, b, a],
    )
    assert payload.participant_ids == [a, b]


def test_update_leaves_time_alone_when_not_sent():
    assert MajlisUpdate().starts_at_utc() is None


def test_update_converts_time_when_sent():
    patch = MajlisUpdate(starts_at_local=datetime(2026, 12, 31, 23, 45))
    # 23:45 +05 on 31 Dec == 18:45 UTC the same day
    assert patch.starts_at_utc() == datetime(2026, 12, 31, 18, 45, tzinfo=timezone.utc)


def test_aware_datetime_is_respected_rather_than_reinterpreted():
    """A client that does send an offset is trusted — we only *assume*
    Tashkent when nothing was stated."""
    payload = MajlisCreate(
        title="Majlis",
        starts_at_local=datetime(2026, 8, 3, 15, 30, tzinfo=timezone.utc),
    )
    assert payload.starts_at_utc() == datetime(2026, 8, 3, 15, 30, tzinfo=timezone.utc)
