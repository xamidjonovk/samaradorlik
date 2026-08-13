from collections import Counter
from datetime import datetime, timezone

import pytest

from scripts.control_plan_2026_08_07_data import (
    DEFAULT_PASSWORD,
    DEPARTMENTS,
    MAYORS,
    TASKS,
    TASK_SOURCE_DEFAULT_NAME,
    TASK_SOURCE_NORMALIZED_NAME,
    TASK_TITLE_MAX_LENGTH,
    SUPERVISOR_USERNAMES,
    DeadlineKind,
    normalize_task_source_name,
    resolve_deadline,
    task_title,
)


def test_control_plan_seed_has_all_docx_rows_and_required_credentials():
    assert len(TASKS) == 31
    assert Counter(item.department_code for item in TASKS) == {
        "OHANGARON_SHAHAR": 7,
        "OHANGARON_TUMAN": 13,
        "ANGREN_SHAHAR": 11,
    }
    assert DEFAULT_PASSWORD == "12345678"
    assert len(DEPARTMENTS) == 22
    assert len(MAYORS) == 22
    assert {mayor.username for mayor in MAYORS}.issuperset({
        "shoqosimov",
        "norqobilov",
        "rayimov",
    })
    assert {mayor.department_code for mayor in MAYORS} == {
        department.code for department in DEPARTMENTS
    }
    assert len({mayor.username for mayor in MAYORS}) == len(MAYORS)
    assert len({mayor.email for mayor in MAYORS}) == len(MAYORS)
    phones = [mayor.phone for mayor in MAYORS if mayor.phone is not None]
    assert len(set(phones)) == len(phones)
    assert len({task.content for task in TASKS}) == len(TASKS)
    titles = [task_title(number, task.content) for number, task in enumerate(TASKS, 1)]
    assert all(len(title) <= TASK_TITLE_MAX_LENGTH for title in titles)
    assert all(title.startswith(f"{number}. ") for number, title in enumerate(titles, 1))
    assert titles[0].startswith("1. ")
    assert titles[-1].startswith("31. ")
    assert Counter(task.deadline_kind for task in TASKS) == {
        DeadlineKind.AUGUST_14: 12,
        DeadlineKind.TWO_DAYS: 2,
        DeadlineKind.THREE_DAYS: 8,
        DeadlineKind.ONE_WEEK: 3,
        DeadlineKind.TWO_WEEKS: 1,
        DeadlineKind.UNSPECIFIED: 4,
        DeadlineKind.PERMANENT: 1,
    }
    assert SUPERVISOR_USERNAMES == ("jorayev", "bexruzi")
    assert len(TASKS) * len(SUPERVISOR_USERNAMES) == 62


def test_deadlines_are_resolved_from_assignment_time():
    assigned_at = datetime(2026, 8, 13, 7, 30, tzinfo=timezone.utc)

    assert resolve_deadline(DeadlineKind.TWO_DAYS, assigned_at) == datetime(
        2026, 8, 15, 18, 59, 59, tzinfo=timezone.utc
    )
    assert resolve_deadline(DeadlineKind.THREE_DAYS, assigned_at) == datetime(
        2026, 8, 16, 18, 59, 59, tzinfo=timezone.utc
    )
    assert resolve_deadline(DeadlineKind.ONE_WEEK, assigned_at) == datetime(
        2026, 8, 20, 18, 59, 59, tzinfo=timezone.utc
    )
    assert resolve_deadline(DeadlineKind.TWO_WEEKS, assigned_at) == datetime(
        2026, 8, 27, 18, 59, 59, tzinfo=timezone.utc
    )
    assert resolve_deadline(DeadlineKind.AUGUST_14, assigned_at) == datetime(
        2026, 8, 14, 18, 59, 59, tzinfo=timezone.utc
    )
    assert resolve_deadline(DeadlineKind.UNSPECIFIED, assigned_at) is None
    assert resolve_deadline(DeadlineKind.PERMANENT, assigned_at) is None

    with pytest.raises(ValueError, match="timezone-aware"):
        resolve_deadline(DeadlineKind.TWO_DAYS, assigned_at.replace(tzinfo=None))


def test_task_source_name_accepts_both_admin_catalogue_spellings():
    assert TASK_SOURCE_DEFAULT_NAME == "O. Tursunov"
    assert normalize_task_source_name("O. Tursunov") == TASK_SOURCE_NORMALIZED_NAME
    assert normalize_task_source_name("O.Tursunov") == TASK_SOURCE_NORMALIZED_NAME
    assert normalize_task_source_name("  o.   TURSUNOV  ") == TASK_SOURCE_NORMALIZED_NAME
    assert normalize_task_source_name("O Tursunov") != TASK_SOURCE_NORMALIZED_NAME
