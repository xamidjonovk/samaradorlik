"""Recurrence domain service — RBAC + cron schedule helpers."""
import calendar
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from croniter import croniter

from app.shared.core.rbac import Role
from app.domains.recurrences.models import RecurrenceType, TaskRecurrence
from app.domains.users.models import User


def can_manage(user: User, rec: TaskRecurrence) -> bool:
    if user.role in (Role.SUPER_ADMIN, Role.RAHBAR):
        return True
    return rec.created_by == user.id


def compute_next(cron_expr: str, tz_name: str, base: Optional[datetime] = None) -> datetime:
    """Compute the next cron fire time for a legacy raw-cron recurrence."""
    tz = ZoneInfo(tz_name)
    base_local = (base or datetime.now(timezone.utc)).astimezone(tz)
    itr = croniter(cron_expr, base_local)
    return itr.get_next(datetime).astimezone(timezone.utc)


def build_cron_expr(
    recurrence_type: RecurrenceType,
    time_of_day: time,
    day_of_week: Optional[int] = None,
    day_of_month: Optional[int] = None,
    quarter_start_month: Optional[list] = None,
) -> str:
    """Derive a stored cron expression from structured recurrence fields.

    All structured recurrences generate at 00:00 local time; time_of_day
    controls the *deadline* of the materialized task (handled in recurring.py),
    not the generation time.

    day_of_week convention: 0=Monday..6=Sunday (spec + Python weekday()).
    Standard cron uses 0=Sunday..6=Saturday, so conversion is:
        cron_dow = (spec_dow + 1) % 7
    """
    if recurrence_type == RecurrenceType.DAILY:
        return "0 0 * * *"

    if recurrence_type == RecurrenceType.WEEKLY:
        cron_dow = (day_of_week + 1) % 7
        return f"0 0 * * {cron_dow}"

    if recurrence_type == RecurrenceType.MONTHLY:
        return f"0 0 {day_of_month} * *"

    if recurrence_type == RecurrenceType.QUARTERLY:
        months = sorted(quarter_start_month or [1, 4, 7, 10])
        months_str = ",".join(str(m) for m in months)
        return f"0 0 {day_of_month} {months_str} *"

    raise ValueError(f"Unknown recurrence_type: {recurrence_type}")


def compute_next_structured(
    rec: TaskRecurrence,
    after: Optional[datetime] = None,
) -> datetime:
    """Compute next_run_at for a structured recurrence with month-end clamping.

    Month-end clamping: if day_of_month=31 and the next eligible month only has
    28 days, fire on the 28th (last day of that month) instead of skipping it.

    For legacy rows (recurrence_type IS NULL) use compute_next() instead.
    """
    tz = ZoneInfo(rec.timezone)
    now_local = (after or datetime.now(timezone.utc)).astimezone(tz)
    today = now_local.date()

    rtype = rec.recurrence_type

    if rtype == RecurrenceType.DAILY:
        next_date = today + timedelta(days=1)
        return _midnight_utc(next_date, tz)

    if rtype == RecurrenceType.WEEKLY:
        # Python weekday(): 0=Monday..6=Sunday — same as spec, no conversion.
        target_dow = rec.day_of_week
        days_ahead = (target_dow - today.weekday()) % 7
        if days_ahead == 0:
            days_ahead = 7  # today's occurrence already passed (or is now)
        return _midnight_utc(today + timedelta(days=days_ahead), tz)

    if rtype == RecurrenceType.MONTHLY:
        dom = rec.day_of_month
        # Start from offset=0 (current month) so an upcoming day this month is found first.
        for offset in range(14):
            year, month = _add_months(today.year, today.month, offset)
            _, days_in = calendar.monthrange(year, month)
            candidate = date(year, month, min(dom, days_in))
            if candidate > today:
                return _midnight_utc(candidate, tz)
        raise ValueError("compute_next_structured: could not find next monthly occurrence")

    if rtype == RecurrenceType.QUARTERLY:
        months = sorted(rec.quarter_start_month or [1, 4, 7, 10])
        dom = rec.day_of_month
        # Start from offset=0 (current month) so upcoming days this month are considered.
        for offset in range(14):
            year, month = _add_months(today.year, today.month, offset)
            if month not in months:
                continue
            _, days_in = calendar.monthrange(year, month)
            candidate = date(year, month, min(dom, days_in))
            if candidate > today:
                return _midnight_utc(candidate, tz)
        raise ValueError("compute_next_structured: could not find next quarterly occurrence")

    raise ValueError(f"compute_next_structured: unknown recurrence_type {rtype}")


def occurrence_deadline(
    run_at: datetime,
    tz_name: str,
    time_of_day: time,
) -> datetime:
    """Deadline of the occurrence that fires on `run_at`'s local day.

    Structured recurrences are generated at local midnight (see build_cron_expr);
    `time_of_day` is the deadline clock time, not the generation time. So the
    occurrence generated on a given local day is due that same day at
    `time_of_day`.

    Used in two places so both agree by construction:
      • task creation — the template task's own deadline (first occurrence)
      • recurring.materialize_one — every generated occurrence
    """
    tz = ZoneInfo(tz_name)
    local_day = run_at.astimezone(tz).date()
    return datetime.combine(local_day, time_of_day, tzinfo=tz).astimezone(timezone.utc)


def next_generation_at(
    rec: TaskRecurrence,
    after: Optional[datetime] = None,
) -> datetime:
    """When the NEXT occurrence must be created — i.e. the current one's deadline.

    A daily 20:00 task is generated the moment 20:00 passes, and the generated
    task is due at the following 20:00. So the assignee always has the upcoming
    occurrence in their list instead of waiting for local midnight (the old
    rule, which left a gap between "today's occurrence is overdue" and
    "tomorrow's occurrence exists").

    Same instant as first_occurrence_deadline() by construction: the occurrence
    created at generation time is due at the next time_of_day after it.
    """
    return first_occurrence_deadline(rec, after)


def first_occurrence_deadline(
    rec: TaskRecurrence,
    after: Optional[datetime] = None,
) -> datetime:
    """Deadline of the FIRST occurrence — today when its clock time is still ahead.

    compute_next_structured() answers "when does the generator next fire", and it
    deliberately skips today (generation happens at local midnight, so today's
    midnight is already gone). That is the wrong question for the template task's
    deadline: a daily 20:00 recurrence created at 19:40 is due tonight, not
    tomorrow night.

    So: if today still matches the recurrence pattern AND time_of_day has not
    passed yet, the first deadline is today. Otherwise fall back to the next
    generated occurrence's day.

    The recurrence's own next_run_at is untouched — this only decides the
    deadline of the task created alongside it.
    """
    tz = ZoneInfo(rec.timezone)
    now_local = (after or datetime.now(timezone.utc)).astimezone(tz)
    today = now_local.date()

    candidate = datetime.combine(today, rec.time_of_day, tzinfo=tz)
    if candidate > now_local and _day_matches(rec, today):
        return candidate.astimezone(timezone.utc)

    return occurrence_deadline(
        compute_next_structured(rec, after), rec.timezone, rec.time_of_day
    )


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _day_matches(rec: TaskRecurrence, d: date) -> bool:
    """Does local date `d` fall on the recurrence pattern?

    Month-end clamping matches compute_next_structured: day_of_month=31 in a
    30-day month means the 30th.
    """
    rtype = rec.recurrence_type

    if rtype == RecurrenceType.DAILY:
        return True

    if rtype == RecurrenceType.WEEKLY:
        return d.weekday() == rec.day_of_week

    if rtype in (RecurrenceType.MONTHLY, RecurrenceType.QUARTERLY):
        if rtype == RecurrenceType.QUARTERLY:
            months = sorted(rec.quarter_start_month or [1, 4, 7, 10])
            if d.month not in months:
                return False
        _, days_in = calendar.monthrange(d.year, d.month)
        return d.day == min(rec.day_of_month, days_in)

    return False

def _midnight_utc(d: date, tz: ZoneInfo) -> datetime:
    """Return midnight of date d in the given timezone as UTC-aware datetime."""
    return datetime.combine(d, time(0, 0), tzinfo=tz).astimezone(timezone.utc)


def _add_months(year: int, month: int, offset: int) -> tuple[int, int]:
    """Advance (year, month) by offset months."""
    total = month - 1 + offset
    return year + total // 12, total % 12 + 1
