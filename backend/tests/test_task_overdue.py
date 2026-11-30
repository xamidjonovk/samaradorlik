"""Unit tests for the "is this task late?" rule (app/domains/tasks/overdue.py).

The DELAYED flag row is written by a 15-minute Celery job, so every consumer
that only asked `has_flag()` was blind for up to 15 minutes: the task stayed
out of the "Kechikkan topshiriqlar" filter and slipped past the §7 gate. These
tests pin the derived rule that closes that window — including the part that
kept biting us, that "late" must survive completion so a late-but-finished
task still lands in the Bajarilgan bucket.

Pure Python, no DB:
    docker exec asliddin_api pytest -v tests/test_task_overdue.py
"""
from __future__ import annotations

import types
from datetime import datetime, timedelta, timezone

from app.domains.tasks.models import TaskFlagType, TaskStatus
from app.domains.tasks.overdue import deadline_passed, with_derived_flag

NOW = datetime(2026, 7, 31, 12, 0, tzinfo=timezone.utc)


def _task(**kw):
    defaults = dict(
        deadline=None,
        deadline_paused_at=None,
        status=TaskStatus.ASSIGNED,
        completed_at=None,
    )
    defaults.update(kw)
    return types.SimpleNamespace(**defaults)


class TestOpenTasks:
    def test_deadline_in_the_past_is_late(self):
        t = _task(deadline=NOW - timedelta(minutes=1))
        assert deadline_passed(t, NOW) is True

    def test_deadline_in_the_future_is_not_late(self):
        t = _task(deadline=NOW + timedelta(hours=1))
        assert deadline_passed(t, NOW) is False

    def test_no_deadline_is_never_late(self):
        assert deadline_passed(_task(), NOW) is False

    def test_paused_deadline_is_not_late(self):
        t = _task(deadline=NOW - timedelta(days=1), deadline_paused_at=NOW)
        assert deadline_passed(t, NOW) is False

    def test_naive_deadline_is_treated_as_utc(self):
        t = _task(deadline=datetime(2026, 7, 31, 11, 0))
        assert deadline_passed(t, NOW) is True

    def test_in_review_can_still_be_late(self):
        t = _task(deadline=NOW - timedelta(hours=2), status=TaskStatus.IN_REVIEW)
        assert deadline_passed(t, NOW) is True


class TestFinishedTasks:
    """Late has to survive completion — the tasks page splits delayed work
    into Bajarilmagan / Bajarilgan."""

    def test_completed_after_deadline_stays_late(self):
        t = _task(
            deadline=NOW - timedelta(hours=3),
            status=TaskStatus.COMPLETED,
            completed_at=NOW - timedelta(hours=1),
        )
        assert deadline_passed(t, NOW) is True

    def test_completed_before_deadline_is_not_late(self):
        t = _task(
            deadline=NOW + timedelta(hours=3),
            status=TaskStatus.COMPLETED,
            completed_at=NOW,
        )
        assert deadline_passed(t, NOW) is False

    def test_archived_after_deadline_stays_late(self):
        t = _task(
            deadline=NOW - timedelta(days=2),
            status=TaskStatus.ARCHIVED,
            completed_at=NOW - timedelta(days=1),
        )
        assert deadline_passed(t, NOW) is True

    def test_completed_without_timestamp_is_not_guessed(self):
        t = _task(deadline=NOW - timedelta(days=2), status=TaskStatus.COMPLETED)
        assert deadline_passed(t, NOW) is False

    def test_cancelled_is_not_the_executors_debt(self):
        t = _task(deadline=NOW - timedelta(days=1), status=TaskStatus.CANCELLED)
        assert deadline_passed(t, NOW) is False

    def test_locked_waits_on_a_parent_so_it_is_not_late(self):
        t = _task(deadline=NOW - timedelta(days=1), status=TaskStatus.LOCKED)
        assert deadline_passed(t, NOW) is False


class TestDerivedChip:
    def test_chip_added_when_job_has_not_run_yet(self):
        t = _task(deadline=NOW - timedelta(minutes=5))
        # `with_derived_flag` uses the real clock, so use a long-past deadline.
        t.deadline = datetime(2020, 1, 1, tzinfo=timezone.utc)
        assert with_derived_flag([], t) == [TaskFlagType.DELAYED]

    def test_chip_not_duplicated_when_row_exists(self):
        t = _task(deadline=datetime(2020, 1, 1, tzinfo=timezone.utc))
        assert with_derived_flag([TaskFlagType.DELAYED], t) == [TaskFlagType.DELAYED]

    def test_other_flags_are_preserved(self):
        t = _task(deadline=datetime(2020, 1, 1, tzinfo=timezone.utc))
        out = with_derived_flag([TaskFlagType.BLOCKED], t)
        assert out == [TaskFlagType.BLOCKED, TaskFlagType.DELAYED]

    def test_on_time_task_gets_no_chip(self):
        t = _task(deadline=datetime(2999, 1, 1, tzinfo=timezone.utc))
        assert with_derived_flag([], t) == []
