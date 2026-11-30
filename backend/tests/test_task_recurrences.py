"""Unit tests for structured recurrence logic (samaradorlik-5ti.6 — backend portion).

Coverage:
- build_cron_expr() for each RecurrenceType
- compute_next_structured() next_run_at for each type
- Month-end clamping edge case (day_of_month=31 in February)
- Pydantic validation errors for incorrect field combinations per type

These are pure Python unit tests — no database, no Celery, no HTTP client needed.
Run inside the api container:
    docker exec hokimiyat_api pytest -v tests/test_task_recurrences.py
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

import types

from app.domains.recurrences.models import RecurrenceType
from app.domains.recurrences.schemas import TaskRecurrenceCreate, TaskRecurrenceInline
from app.domains.recurrences.service import (
    _add_months,
    _midnight_utc,
    build_cron_expr,
    compute_next_structured,
    first_occurrence_deadline,
    next_generation_at,
    occurrence_deadline,
)

TZ_NAME = "Asia/Tashkent"
TZ = ZoneInfo(TZ_NAME)

# Dummy UUID for schemas that require template_task_id
_TASK_ID = uuid.uuid4()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _rec(**kwargs) -> types.SimpleNamespace:
    """Build a minimal recurrence-like namespace for testing compute_next_structured.

    Uses SimpleNamespace so SQLAlchemy instrumentation is not involved — the
    service functions only read plain attributes, so a lightweight stand-in is
    fine for unit tests.
    """
    defaults = dict(
        id=str(uuid.uuid4()),
        name="test",
        cron_expr="0 0 * * *",
        timezone=TZ_NAME,
        template_task_id=str(_TASK_ID),
        created_by=str(uuid.uuid4()),
        active=True,
        recurrence_type=None,
        time_of_day=None,
        day_of_week=None,
        day_of_month=None,
        quarter_start_month=None,
    )
    defaults.update(kwargs)
    return types.SimpleNamespace(**defaults)


def _utc_dt(y: int, m: int, d: int, h: int = 0, minute: int = 0) -> datetime:
    return datetime(y, m, d, h, minute, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# build_cron_expr tests
# ---------------------------------------------------------------------------

class TestBuildCronExpr:

    def test_daily(self):
        expr = build_cron_expr(RecurrenceType.DAILY, time(9, 30))
        assert expr == "0 0 * * *"

    def test_weekly_monday(self):
        # day_of_week=0 (Monday spec) → cron 1 (Monday in standard cron)
        expr = build_cron_expr(RecurrenceType.WEEKLY, time(8, 0), day_of_week=0)
        assert expr == "0 0 * * 1"

    def test_weekly_sunday(self):
        # day_of_week=6 (Sunday spec) → cron 0 (Sunday in standard cron)
        expr = build_cron_expr(RecurrenceType.WEEKLY, time(8, 0), day_of_week=6)
        assert expr == "0 0 * * 0"

    def test_weekly_saturday(self):
        # day_of_week=5 (Saturday spec) → cron 6 (Saturday in standard cron)
        expr = build_cron_expr(RecurrenceType.WEEKLY, time(8, 0), day_of_week=5)
        assert expr == "0 0 * * 6"

    def test_monthly_day_10(self):
        expr = build_cron_expr(RecurrenceType.MONTHLY, time(10, 0), day_of_month=10)
        assert expr == "0 0 10 * *"

    def test_monthly_day_31(self):
        expr = build_cron_expr(RecurrenceType.MONTHLY, time(17, 0), day_of_month=31)
        assert expr == "0 0 31 * *"

    def test_quarterly_default_months(self):
        expr = build_cron_expr(
            RecurrenceType.QUARTERLY, time(9, 0),
            day_of_month=15,
            quarter_start_month=[1, 4, 7, 10],
        )
        assert expr == "0 0 15 1,4,7,10 *"

    def test_quarterly_custom_months(self):
        expr = build_cron_expr(
            RecurrenceType.QUARTERLY, time(9, 0),
            day_of_month=1,
            quarter_start_month=[3, 6, 9, 12],
        )
        assert expr == "0 0 1 3,6,9,12 *"

    def test_quarterly_months_sorted(self):
        # Months are sorted regardless of input order.
        expr = build_cron_expr(
            RecurrenceType.QUARTERLY, time(9, 0),
            day_of_month=5,
            quarter_start_month=[10, 1, 7, 4],
        )
        assert expr == "0 0 5 1,4,7,10 *"


# ---------------------------------------------------------------------------
# compute_next_structured — next_run_at computation
# ---------------------------------------------------------------------------

class TestComputeNextStructured:

    def _after(self, y, m, d, h=0, minute=0) -> datetime:
        """UTC datetime in Tashkent day context."""
        # Build a local-time reference in Tashkent (UTC+5) then convert
        local = datetime(y, m, d, h, minute, tzinfo=TZ)
        return local.astimezone(timezone.utc)

    # --- DAILY ---

    def test_daily_returns_next_midnight(self):
        rec = _rec(recurrence_type=RecurrenceType.DAILY, time_of_day=time(9, 0))
        # After 2026-07-15 02:00 UTC → local 07:00 → next midnight local = 2026-07-16 00:00 local
        after = datetime(2026, 7, 15, 2, 0, tzinfo=timezone.utc)
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2026, 7, 16), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected

    def test_daily_from_late_in_day(self):
        rec = _rec(recurrence_type=RecurrenceType.DAILY, time_of_day=time(23, 59))
        # Local date is already in day D, so next is D+1
        after = datetime(2026, 7, 30, 18, 0, tzinfo=TZ).astimezone(timezone.utc)
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2026, 7, 31), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected

    # --- WEEKLY ---

    def test_weekly_next_occurrence(self):
        # day_of_week=2 (Wednesday spec = Python Wednesday). Today is Monday 2026-07-27.
        # Next Wednesday = 2026-07-29.
        rec = _rec(recurrence_type=RecurrenceType.WEEKLY, time_of_day=time(9, 0), day_of_week=2)
        # 2026-07-27 is a Monday
        after = datetime(2026, 7, 27, 0, 0, tzinfo=TZ).astimezone(timezone.utc)
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2026, 7, 29), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected

    def test_weekly_wraps_to_next_week(self):
        # day_of_week=0 (Monday). Today is also Monday → next Monday = 7 days later.
        rec = _rec(recurrence_type=RecurrenceType.WEEKLY, time_of_day=time(9, 0), day_of_week=0)
        after = datetime(2026, 7, 27, 0, 0, tzinfo=TZ).astimezone(timezone.utc)  # Monday
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2026, 8, 3), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected

    # --- MONTHLY ---

    def test_monthly_same_month_not_yet(self):
        # day_of_month=20, today is the 10th → next occurrence is the 20th of the same month.
        rec = _rec(recurrence_type=RecurrenceType.MONTHLY, time_of_day=time(9, 0), day_of_month=20)
        after = datetime(2026, 7, 10, 0, 0, tzinfo=TZ).astimezone(timezone.utc)
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2026, 7, 20), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected

    def test_monthly_already_past_this_month(self):
        # day_of_month=10, today is the 15th → next occurrence is the 10th of next month.
        rec = _rec(recurrence_type=RecurrenceType.MONTHLY, time_of_day=time(9, 0), day_of_month=10)
        after = datetime(2026, 7, 15, 0, 0, tzinfo=TZ).astimezone(timezone.utc)
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2026, 8, 10), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected

    # --- QUARTERLY ---

    def test_quarterly_next_quarter_month(self):
        # quarter_start_month=[1,4,7,10], day_of_month=15.
        # Today = 2026-07-20 (July 15 already past) → next = 2026-10-15.
        rec = _rec(
            recurrence_type=RecurrenceType.QUARTERLY,
            time_of_day=time(9, 0),
            day_of_month=15,
            quarter_start_month=[1, 4, 7, 10],
        )
        after = datetime(2026, 7, 20, 0, 0, tzinfo=TZ).astimezone(timezone.utc)
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2026, 10, 15), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected

    def test_quarterly_first_upcoming(self):
        # day_of_month=1, quarter_start_month=[1,4,7,10].
        # Today = 2026-01-05 (Jan 1 already past) → next = 2026-04-01.
        rec = _rec(
            recurrence_type=RecurrenceType.QUARTERLY,
            time_of_day=time(9, 0),
            day_of_month=1,
            quarter_start_month=[1, 4, 7, 10],
        )
        after = datetime(2026, 1, 5, 0, 0, tzinfo=TZ).astimezone(timezone.utc)
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2026, 4, 1), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected


# ---------------------------------------------------------------------------
# Month-end clamping edge cases
# ---------------------------------------------------------------------------

class TestMonthEndClamping:

    def test_monthly_day31_in_february_clamps_to_28(self):
        # day_of_month=31, today=2026-01-31 (Jan 31 already past).
        # Next month is February 2026 (non-leap) → clamp to Feb 28.
        rec = _rec(recurrence_type=RecurrenceType.MONTHLY, time_of_day=time(9, 0), day_of_month=31)
        after = datetime(2026, 1, 31, 0, 0, tzinfo=TZ).astimezone(timezone.utc)
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2026, 2, 28), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected

    def test_monthly_day31_in_february_leap_year_clamps_to_29(self):
        # 2028 is a leap year. day_of_month=31, today=2028-01-31.
        # Next = Feb 2028 → clamp to Feb 29.
        rec = _rec(recurrence_type=RecurrenceType.MONTHLY, time_of_day=time(9, 0), day_of_month=31)
        after = datetime(2028, 1, 31, 0, 0, tzinfo=TZ).astimezone(timezone.utc)
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2028, 2, 29), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected

    def test_monthly_day31_in_april_clamps_to_30(self):
        # April only has 30 days. day_of_month=31, today=2026-03-31.
        # Next = April 2026 → clamp to April 30.
        rec = _rec(recurrence_type=RecurrenceType.MONTHLY, time_of_day=time(9, 0), day_of_month=31)
        after = datetime(2026, 3, 31, 0, 0, tzinfo=TZ).astimezone(timezone.utc)
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2026, 4, 30), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected

    def test_quarterly_day31_in_feb_clamps(self):
        # quarter_start_month=[2,5,8,11] (unusual quarterly), day_of_month=31.
        # today=2026-01-31 → next quarter month is February 2026 → clamp to Feb 28.
        rec = _rec(
            recurrence_type=RecurrenceType.QUARTERLY,
            time_of_day=time(9, 0),
            day_of_month=31,
            quarter_start_month=[2, 5, 8, 11],
        )
        after = datetime(2026, 1, 31, 0, 0, tzinfo=TZ).astimezone(timezone.utc)
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2026, 2, 28), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected

    def test_monthly_day29_in_non_leap_feb(self):
        # 2026 is not a leap year. day_of_month=29 → Feb 28.
        rec = _rec(recurrence_type=RecurrenceType.MONTHLY, time_of_day=time(9, 0), day_of_month=29)
        after = datetime(2026, 1, 31, 0, 0, tzinfo=TZ).astimezone(timezone.utc)
        result = compute_next_structured(rec, after)
        expected = datetime.combine(date(2026, 2, 28), time(0, 0), tzinfo=TZ).astimezone(timezone.utc)
        assert result == expected


# ---------------------------------------------------------------------------
# Pydantic schema validation
# ---------------------------------------------------------------------------

class TestRecurrenceSchemaValidation:

    # --- TaskRecurrenceCreate ---

    def test_legacy_create_valid(self):
        data = TaskRecurrenceCreate(
            name="daily cron",
            template_task_id=_TASK_ID,
            cron_expr="0 0 * * *",
        )
        assert data.recurrence_type is None
        assert data.cron_expr == "0 0 * * *"

    def test_structured_daily_valid(self):
        data = TaskRecurrenceCreate(
            name="daily structured",
            template_task_id=_TASK_ID,
            recurrence_type=RecurrenceType.DAILY,
            time_of_day=time(9, 0),
        )
        assert data.recurrence_type == RecurrenceType.DAILY
        assert data.cron_expr is None

    def test_structured_weekly_requires_day_of_week(self):
        with pytest.raises(ValidationError) as exc_info:
            TaskRecurrenceCreate(
                name="weekly no dow",
                template_task_id=_TASK_ID,
                recurrence_type=RecurrenceType.WEEKLY,
                time_of_day=time(9, 0),
                # day_of_week missing
            )
        errors = exc_info.value.errors()
        assert any("day_of_week" in str(e) for e in errors)

    def test_structured_weekly_valid(self):
        data = TaskRecurrenceCreate(
            name="weekly",
            template_task_id=_TASK_ID,
            recurrence_type=RecurrenceType.WEEKLY,
            time_of_day=time(9, 0),
            day_of_week=1,
        )
        assert data.day_of_week == 1

    def test_structured_monthly_requires_day_of_month(self):
        with pytest.raises(ValidationError) as exc_info:
            TaskRecurrenceCreate(
                name="monthly no dom",
                template_task_id=_TASK_ID,
                recurrence_type=RecurrenceType.MONTHLY,
                time_of_day=time(9, 0),
                # day_of_month missing
            )
        errors = exc_info.value.errors()
        assert any("day_of_month" in str(e) for e in errors)

    def test_structured_monthly_valid(self):
        data = TaskRecurrenceCreate(
            name="monthly",
            template_task_id=_TASK_ID,
            recurrence_type=RecurrenceType.MONTHLY,
            time_of_day=time(9, 0),
            day_of_month=15,
        )
        assert data.day_of_month == 15

    def test_structured_quarterly_defaults_months(self):
        data = TaskRecurrenceCreate(
            name="quarterly",
            template_task_id=_TASK_ID,
            recurrence_type=RecurrenceType.QUARTERLY,
            time_of_day=time(9, 0),
            day_of_month=10,
        )
        assert data.quarter_start_month == [1, 4, 7, 10]

    def test_structured_quarterly_requires_day_of_month(self):
        with pytest.raises(ValidationError) as exc_info:
            TaskRecurrenceCreate(
                name="quarterly no dom",
                template_task_id=_TASK_ID,
                recurrence_type=RecurrenceType.QUARTERLY,
                time_of_day=time(9, 0),
            )
        errors = exc_info.value.errors()
        assert any("day_of_month" in str(e) for e in errors)

    def test_structured_requires_time_of_day(self):
        with pytest.raises(ValidationError) as exc_info:
            TaskRecurrenceCreate(
                name="daily no tod",
                template_task_id=_TASK_ID,
                recurrence_type=RecurrenceType.DAILY,
                # time_of_day missing
            )
        errors = exc_info.value.errors()
        assert any("time_of_day" in str(e) for e in errors)

    def test_legacy_requires_cron_expr(self):
        with pytest.raises(ValidationError) as exc_info:
            TaskRecurrenceCreate(
                name="no cron",
                template_task_id=_TASK_ID,
                # neither cron_expr nor recurrence_type
            )
        errors = exc_info.value.errors()
        assert any("cron_expr" in str(e) for e in errors)

    def test_legacy_invalid_cron_expr_rejected(self):
        with pytest.raises(ValidationError) as exc_info:
            TaskRecurrenceCreate(
                name="bad cron",
                template_task_id=_TASK_ID,
                cron_expr="not a cron",
            )
        errors = exc_info.value.errors()
        assert any("cron" in str(e).lower() for e in errors)

    def test_quarter_start_month_out_of_range(self):
        with pytest.raises(ValidationError) as exc_info:
            TaskRecurrenceCreate(
                name="bad qsm",
                template_task_id=_TASK_ID,
                recurrence_type=RecurrenceType.QUARTERLY,
                time_of_day=time(9, 0),
                day_of_month=5,
                quarter_start_month=[0, 4, 7, 13],  # 0 and 13 invalid
            )
        errors = exc_info.value.errors()
        assert any("quarter_start_month" in str(e) for e in errors)

    # --- TaskRecurrenceInline (no template_task_id) ---

    def test_inline_daily_valid(self):
        data = TaskRecurrenceInline(
            name="inline daily",
            recurrence_type=RecurrenceType.DAILY,
            time_of_day=time(8, 0),
        )
        assert data.recurrence_type == RecurrenceType.DAILY

    def test_inline_weekly_missing_dow(self):
        with pytest.raises(ValidationError) as exc_info:
            TaskRecurrenceInline(
                name="inline weekly",
                recurrence_type=RecurrenceType.WEEKLY,
                time_of_day=time(8, 0),
            )
        errors = exc_info.value.errors()
        assert any("day_of_week" in str(e) for e in errors)

    def test_inline_legacy_valid(self):
        data = TaskRecurrenceInline(
            name="inline legacy",
            cron_expr="0 8 * * 1",
        )
        assert data.cron_expr == "0 8 * * 1"


# ---------------------------------------------------------------------------
# occurrence_deadline — the recurring task's due clock time
# ---------------------------------------------------------------------------

class TestOccurrenceDeadline:
    """A recurring task is due at its own recurrence time, not at the business
    calendar default. The template task (created with the recurrence) and every
    materialized occurrence must land on the same clock time."""

    def test_daily_uses_recurrence_time_not_business_default(self):
        # Recurrence created 30 July 13:00 local, daily at 06:30.
        rec = _rec(recurrence_type=RecurrenceType.DAILY, time_of_day=time(6, 30))
        after = datetime(2026, 7, 30, 8, 0, tzinfo=timezone.utc)  # 13:00 Tashkent
        next_run = compute_next_structured(rec, after)

        deadline = occurrence_deadline(next_run, TZ_NAME, time(6, 30))
        local = deadline.astimezone(TZ)
        assert (local.hour, local.minute) == (6, 30)
        assert local.date() == date(2026, 7, 31)

    def test_weekly_lands_on_target_weekday_at_time(self):
        rec = _rec(
            recurrence_type=RecurrenceType.WEEKLY,
            day_of_week=0,  # Monday
            time_of_day=time(18, 45),
        )
        after = datetime(2026, 7, 30, 8, 0, tzinfo=timezone.utc)  # Thursday
        next_run = compute_next_structured(rec, after)

        local = occurrence_deadline(next_run, TZ_NAME, time(18, 45)).astimezone(TZ)
        assert local.weekday() == 0
        assert (local.hour, local.minute) == (18, 45)

    def test_monthly_keeps_day_and_time(self):
        rec = _rec(
            recurrence_type=RecurrenceType.MONTHLY,
            day_of_month=10,
            time_of_day=time(9, 0),
        )
        after = datetime(2026, 7, 30, 8, 0, tzinfo=timezone.utc)
        next_run = compute_next_structured(rec, after)

        local = occurrence_deadline(next_run, TZ_NAME, time(9, 0)).astimezone(TZ)
        assert local.day == 10
        assert (local.hour, local.minute) == (9, 0)

    def test_midnight_time_of_day_stays_on_occurrence_day(self):
        # 00:00 is the boundary case: the generation instant and the deadline
        # coincide, and must not roll back a day through the UTC conversion.
        rec = _rec(recurrence_type=RecurrenceType.DAILY, time_of_day=time(0, 0))
        after = datetime(2026, 7, 30, 8, 0, tzinfo=timezone.utc)
        next_run = compute_next_structured(rec, after)

        local = occurrence_deadline(next_run, TZ_NAME, time(0, 0)).astimezone(TZ)
        assert local.date() == date(2026, 7, 31)
        assert (local.hour, local.minute) == (0, 0)

    def test_returns_utc_aware(self):
        rec = _rec(recurrence_type=RecurrenceType.DAILY, time_of_day=time(6, 30))
        next_run = compute_next_structured(rec, _utc_dt(2026, 7, 30, 8))
        result = occurrence_deadline(next_run, TZ_NAME, time(6, 30))
        assert result.tzinfo == timezone.utc
        # Tashkent is UTC+5 → 06:30 local = 01:30 UTC
        assert (result.hour, result.minute) == (1, 30)


# ---------------------------------------------------------------------------
# first_occurrence_deadline — today when its clock time has not passed
# ---------------------------------------------------------------------------

def _local(y, m, d, h, minute=0):
    """Tashkent local wall clock -> UTC-aware datetime."""
    return datetime(y, m, d, h, minute, tzinfo=TZ).astimezone(timezone.utc)


class TestFirstOccurrenceDeadline:
    """The template task is due at the next time_of_day that is still ahead —
    including today. compute_next_structured() answers a different question
    (when the generator fires) and always skips today."""

    def test_daily_time_still_ahead_today(self):
        # 30 July 19:40 local, daily at 20:00 -> due tonight, not tomorrow.
        rec = _rec(recurrence_type=RecurrenceType.DAILY, time_of_day=time(20, 0))
        result = first_occurrence_deadline(rec, _local(2026, 7, 30, 19, 40))
        local = result.astimezone(TZ)
        assert local.date() == date(2026, 7, 30)
        assert (local.hour, local.minute) == (20, 0)

    def test_daily_time_already_passed_rolls_to_tomorrow(self):
        rec = _rec(recurrence_type=RecurrenceType.DAILY, time_of_day=time(6, 30))
        result = first_occurrence_deadline(rec, _local(2026, 7, 30, 13, 0))
        local = result.astimezone(TZ)
        assert local.date() == date(2026, 7, 31)
        assert (local.hour, local.minute) == (6, 30)

    def test_daily_exactly_now_rolls_to_tomorrow(self):
        # Equal, not ahead — a deadline of "right now" is useless.
        rec = _rec(recurrence_type=RecurrenceType.DAILY, time_of_day=time(20, 0))
        result = first_occurrence_deadline(rec, _local(2026, 7, 30, 20, 0))
        assert result.astimezone(TZ).date() == date(2026, 7, 31)

    def test_weekly_today_is_target_day_and_time_ahead(self):
        # 30 July 2026 is a Thursday (weekday 3).
        rec = _rec(
            recurrence_type=RecurrenceType.WEEKLY,
            day_of_week=3,
            time_of_day=time(20, 0),
        )
        local = first_occurrence_deadline(rec, _local(2026, 7, 30, 19, 40)).astimezone(TZ)
        assert local.date() == date(2026, 7, 30)
        assert (local.hour, local.minute) == (20, 0)

    def test_weekly_today_is_target_day_but_time_passed(self):
        rec = _rec(
            recurrence_type=RecurrenceType.WEEKLY,
            day_of_week=3,
            time_of_day=time(9, 0),
        )
        local = first_occurrence_deadline(rec, _local(2026, 7, 30, 19, 40)).astimezone(TZ)
        assert local.date() == date(2026, 8, 6)  # next Thursday
        assert (local.hour, local.minute) == (9, 0)

    def test_weekly_other_weekday_uses_next_occurrence(self):
        rec = _rec(
            recurrence_type=RecurrenceType.WEEKLY,
            day_of_week=0,  # Monday
            time_of_day=time(20, 0),
        )
        local = first_occurrence_deadline(rec, _local(2026, 7, 30, 19, 40)).astimezone(TZ)
        assert local.weekday() == 0
        assert local.date() == date(2026, 8, 3)

    def test_monthly_today_is_target_day_and_time_ahead(self):
        rec = _rec(
            recurrence_type=RecurrenceType.MONTHLY,
            day_of_month=30,
            time_of_day=time(20, 0),
        )
        local = first_occurrence_deadline(rec, _local(2026, 7, 30, 19, 40)).astimezone(TZ)
        assert local.date() == date(2026, 7, 30)

    def test_monthly_day31_clamped_month_counts_as_match(self):
        # April has 30 days: day_of_month=31 means the 30th, so 30 April 19:40
        # with a 20:00 time is due tonight.
        rec = _rec(
            recurrence_type=RecurrenceType.MONTHLY,
            day_of_month=31,
            time_of_day=time(20, 0),
        )
        local = first_occurrence_deadline(rec, _local(2026, 4, 30, 19, 40)).astimezone(TZ)
        assert local.date() == date(2026, 4, 30)

    def test_monthly_other_day_uses_next_occurrence(self):
        rec = _rec(
            recurrence_type=RecurrenceType.MONTHLY,
            day_of_month=10,
            time_of_day=time(20, 0),
        )
        local = first_occurrence_deadline(rec, _local(2026, 7, 30, 19, 40)).astimezone(TZ)
        assert local.date() == date(2026, 8, 10)

    def test_quarterly_today_matches_month_and_day(self):
        rec = _rec(
            recurrence_type=RecurrenceType.QUARTERLY,
            day_of_month=10,
            quarter_start_month=[1, 4, 7, 10],
            time_of_day=time(20, 0),
        )
        local = first_occurrence_deadline(rec, _local(2026, 7, 10, 19, 40)).astimezone(TZ)
        assert local.date() == date(2026, 7, 10)

    def test_quarterly_off_month_uses_next_occurrence(self):
        rec = _rec(
            recurrence_type=RecurrenceType.QUARTERLY,
            day_of_month=10,
            quarter_start_month=[1, 4, 7, 10],
            time_of_day=time(20, 0),
        )
        local = first_occurrence_deadline(rec, _local(2026, 8, 10, 19, 40)).astimezone(TZ)
        assert local.date() == date(2026, 10, 10)


# ---------------------------------------------------------------------------
# next_generation_at — when the following occurrence is created
# ---------------------------------------------------------------------------

class TestNextGenerationAt:
    """Generation fires when the current occurrence's deadline passes, so the
    assignee always has the upcoming occurrence. The old rule generated at local
    midnight, which left a gap between "today is overdue" and "tomorrow exists"."""

    def test_generation_equals_current_deadline(self):
        rec = _rec(recurrence_type=RecurrenceType.DAILY, time_of_day=time(20, 0))
        now = _local(2026, 7, 30, 19, 40)
        assert next_generation_at(rec, now) == first_occurrence_deadline(rec, now)

    def test_daily_chain_advances_one_day(self):
        """Firing at the scheduled instant produces the NEXT day, never a repeat."""
        rec = _rec(recurrence_type=RecurrenceType.DAILY, time_of_day=time(20, 0))
        first = next_generation_at(rec, _local(2026, 7, 30, 19, 40))
        assert first.astimezone(TZ).date() == date(2026, 7, 30)

        # The generator wakes up at (or just after) `first` and schedules again.
        second = next_generation_at(rec, first)
        assert second.astimezone(TZ).date() == date(2026, 7, 31)
        assert second.astimezone(TZ).hour == 20

        third = next_generation_at(rec, second)
        assert third.astimezone(TZ).date() == date(2026, 8, 1)

    def test_late_scan_does_not_backfill(self):
        """Worker down for two days: the next occurrence is the next FUTURE one,
        not a queue of missed days."""
        rec = _rec(recurrence_type=RecurrenceType.DAILY, time_of_day=time(20, 0))
        result = next_generation_at(rec, _local(2026, 8, 2, 3, 0)).astimezone(TZ)
        assert result.date() == date(2026, 8, 2)
        assert result.hour == 20

    def test_weekly_chain_advances_one_week(self):
        rec = _rec(
            recurrence_type=RecurrenceType.WEEKLY,
            day_of_week=3,  # Thursday
            time_of_day=time(20, 0),
        )
        first = next_generation_at(rec, _local(2026, 7, 30, 19, 40))
        assert first.astimezone(TZ).date() == date(2026, 7, 30)
        second = next_generation_at(rec, first)
        assert second.astimezone(TZ).date() == date(2026, 8, 6)


# ---------------------------------------------------------------------------
# Private helper unit tests
# ---------------------------------------------------------------------------

class TestPrivateHelpers:

    def test_add_months_no_wrap(self):
        assert _add_months(2026, 3, 2) == (2026, 5)

    def test_add_months_wrap_year(self):
        assert _add_months(2026, 11, 2) == (2027, 1)

    def test_add_months_december_plus_one(self):
        assert _add_months(2026, 12, 1) == (2027, 1)

    def test_midnight_utc_round_trip(self):
        d = date(2026, 7, 15)
        result = _midnight_utc(d, TZ)
        # Tashkent is UTC+5; midnight local = 19:00 UTC previous day
        assert result.hour == 19
        assert result.date() == date(2026, 7, 14)
        assert result.tzinfo == timezone.utc
