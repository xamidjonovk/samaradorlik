"""Tests for "Dashboardga fayllar" (dashboard_files).

Run inside the api container:
    docker exec javokhir_api pytest -v tests/test_dashboard_files.py

Covers the two rules the feature turns on:
  * cycle maths — when a period is considered answered and when the assignee
    is nagged again;
  * ticket visibility — the dashboard defaults to uncategorised summaries and
    only ever shows approved ones.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, select
from sqlalchemy.dialects import postgresql

# User.department relationship is resolved by name at first-query time, so the
# whole ORM registry must be populated before any DB test runs.
import app.shared.db.registry  # noqa: F401
from app.domains.dashboard_files import service as svc
from app.domains.dashboard_files.models import (
    DashboardItem,
    DashboardItemCategory,
    DashboardPeriod,
    DashboardSubmission,
    SubmissionStatus,
)
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal

# pytest.ini sets asyncio_mode = auto — async tests need no marker, and a
# module-level one would wrongly tag the sync cycle-maths tests below.


# ── cycle maths (pure) ──────────────────────────────────────────────────────


def test_item_lock_targets_only_dashboard_item_table():
    """Nullable category OUTER JOIN PostgreSQLda umumiy FOR UPDATE bilan
    yiqiladi; lock faqat occurrence egasi bo'lgan item qatoriga tegishi kerak.
    """
    query = (
        svc._item_query()
        .where(DashboardItem.id == uuid.uuid4())
        .with_for_update(of=DashboardItem)
    )
    sql = str(query.compile(dialect=postgresql.dialect()))

    assert "FOR UPDATE OF dashboard_items" in sql
    assert "FOR UPDATE OF dashboard_item_categories" not in sql


def test_cycle_start_is_calendar_aligned():
    """A monthly item asked for on the 30th must not stay satisfied into the
    next month — the window opens on the 1st, not 30 days back."""
    moment = datetime(2026, 8, 30, 17, 45, tzinfo=timezone.utc)

    assert svc.cycle_start(DashboardPeriod.DAILY, moment) == datetime(
        2026, 8, 30, tzinfo=timezone.utc
    )
    # 30 Aug 2026 is a Sunday → the week opened on Monday the 24th.
    assert svc.cycle_start(DashboardPeriod.WEEKLY, moment) == datetime(
        2026, 8, 24, tzinfo=timezone.utc
    )
    assert svc.cycle_start(DashboardPeriod.MONTHLY, moment) == datetime(
        2026, 8, 1, tzinfo=timezone.utc
    )
    assert svc.cycle_start(DashboardPeriod.QUARTERLY, moment) == datetime(
        2026, 7, 1, tzinfo=timezone.utc
    )


def test_next_cycle_start_rolls_the_calendar():
    moment = datetime(2026, 8, 30, 17, 45, tzinfo=timezone.utc)

    assert svc.next_cycle_start(DashboardPeriod.DAILY, moment) == datetime(
        2026, 8, 31, tzinfo=timezone.utc
    )
    assert svc.next_cycle_start(DashboardPeriod.MONTHLY, moment) == datetime(
        2026, 9, 1, tzinfo=timezone.utc
    )
    assert svc.next_cycle_start(DashboardPeriod.QUARTERLY, moment) == datetime(
        2026, 10, 1, tzinfo=timezone.utc
    )


def test_pre_deadline_warning_is_two_hours_before_the_cycle_closes():
    morning = datetime(2026, 8, 30, 9, 0, tzinfo=timezone.utc)

    # Daily cycle closes at midnight → warn at 22:00 the same day.
    assert svc.pre_deadline_notify_at(DashboardPeriod.DAILY, morning) == datetime(
        2026, 8, 30, 22, 0, tzinfo=timezone.utc
    )
    # Monthly cycle closes 1 Sep → warn 31 Aug 22:00.
    assert svc.pre_deadline_notify_at(DashboardPeriod.MONTHLY, morning) == datetime(
        2026, 8, 31, 22, 0, tzinfo=timezone.utc
    )


def test_pre_deadline_warning_never_lands_in_the_past():
    """Item created inside the last two hours of a cycle: the warning for that
    cycle is already gone, so it must roll forward — otherwise the beat task
    fires it on the very next tick."""
    late = datetime(2026, 8, 30, 23, 30, tzinfo=timezone.utc)

    warn = svc.pre_deadline_notify_at(DashboardPeriod.DAILY, late)
    assert warn > late
    assert warn == datetime(2026, 8, 31, 22, 0, tzinfo=timezone.utc)


def test_occurrence_deadlines_are_fixed_at_tashkent_20_00():
    from app.domains.dashboard_files.models import DashboardPeriod
    from app.domains.dashboard_files import service as svc

    now = datetime(2026, 8, 13, 12, tzinfo=timezone.utc)  # 17:00 Tashkent
    daily = svc.next_due_at(DashboardPeriod.DAILY, now)
    weekly = svc.next_due_at(DashboardPeriod.WEEKLY, now)
    monthly = svc.next_due_at(DashboardPeriod.MONTHLY, now)
    quarterly = svc.next_due_at(DashboardPeriod.QUARTERLY, now)
    assert daily == datetime(2026, 8, 13, 15, tzinfo=timezone.utc)
    assert weekly == datetime(2026, 8, 14, 15, tzinfo=timezone.utc)
    assert monthly == datetime(2026, 9, 10, 15, tzinfo=timezone.utc)
    assert quarterly == datetime(2026, 9, 30, 15, tzinfo=timezone.utc)
    due, pre, post = svc.occurrence_schedule(DashboardPeriod.DAILY, now)
    assert pre == due - timedelta(hours=1) and post == due + timedelta(hours=1)


def test_custom_deadline_schedules_cover_every_cadence():
    now = datetime(2026, 8, 13, 12, tzinfo=timezone.utc)  # Thursday 17:00 local
    base = {
        "use_default": False,
        "time": "09:30",
        "weekday": 0,
        "month_day": 25,
        "quarterly_dates": ["02-15", "05-20", "08-14", "11-05"],
    }

    assert svc.next_due_at(DashboardPeriod.DAILY, now, base) == datetime(
        2026, 8, 14, 4, 30, tzinfo=timezone.utc
    )
    assert svc.next_due_at(DashboardPeriod.WEEKLY, now, base) == datetime(
        2026, 8, 17, 4, 30, tzinfo=timezone.utc
    )
    assert svc.next_due_at(DashboardPeriod.MONTHLY, now, base) == datetime(
        2026, 8, 25, 4, 30, tzinfo=timezone.utc
    )
    quarterly = svc.next_due_at(DashboardPeriod.QUARTERLY, now, base)
    assert quarterly == datetime(2026, 8, 14, 4, 30, tzinfo=timezone.utc)
    assert svc.previous_due_at(DashboardPeriod.QUARTERLY, quarterly, base) == datetime(
        2026, 5, 20, 4, 30, tzinfo=timezone.utc
    )


def test_month_day_31_clamps_to_short_month():
    schedule = {
        "use_default": False,
        "time": "20:00",
        "weekday": 4,
        "month_day": 31,
        "quarterly_dates": ["03-31", "06-30", "09-30", "12-31"],
    }
    now = datetime(2027, 2, 1, tzinfo=timezone.utc)
    assert svc.next_due_at(DashboardPeriod.MONTHLY, now, schedule) == datetime(
        2027, 2, 28, 15, tzinfo=timezone.utc
    )


def test_q4_deadline_can_be_in_following_january():
    schedule = {
        "use_default": False,
        "time": "10:00",
        "weekday": 4,
        "month_day": 10,
        "quarterly_dates": ["04-05", "07-05", "10-05", "01-15"],
    }
    now = datetime(2026, 12, 20, tzinfo=timezone.utc)
    due = svc.next_due_at(DashboardPeriod.QUARTERLY, now, schedule)
    assert due == datetime(2027, 1, 15, 5, tzinfo=timezone.utc)
    assert svc.previous_due_at(DashboardPeriod.QUARTERLY, due, schedule) == datetime(
        2026, 10, 5, 5, tzinfo=timezone.utc
    )


def test_occurrence_upload_window_stops_both_reminders():
    due = datetime(2026, 8, 13, 15, tzinfo=timezone.utc)
    upload = SimpleNamespace(
        created_at=datetime(2026, 8, 13, 14, 30, tzinfo=timezone.utc)
    )
    item = SimpleNamespace(
        period=DashboardPeriod.DAILY,
        submissions=[upload],
    )
    assert svc.has_upload_for_occurrence(item, due) is True

    stale = SimpleNamespace(
        created_at=datetime(2026, 8, 12, 14, 30, tzinfo=timezone.utc)
    )
    item.submissions = [stale]
    assert svc.has_upload_for_occurrence(item, due) is False

    quarterly_due = datetime(2026, 9, 30, 15, tzinfo=timezone.utc)
    previous_quarter_upload = SimpleNamespace(
        created_at=datetime(2026, 7, 1, 8, tzinfo=timezone.utc)
    )
    item.period = DashboardPeriod.QUARTERLY
    item.submissions = [previous_quarter_upload]
    assert svc.has_upload_for_occurrence(item, quarterly_due) is True


def _fake_item(period: DashboardPeriod, submissions):
    return SimpleNamespace(period=period, submissions=submissions)


def _fake_submission(created_at: datetime, status: SubmissionStatus):
    return SimpleNamespace(created_at=created_at, status=status)


def test_is_satisfied_only_counts_approved_inside_the_window():
    now = datetime.now(timezone.utc)
    last_month = svc.cycle_start(DashboardPeriod.MONTHLY, now) - timedelta(days=1)

    # Approved, but belongs to the previous cycle → this month is still open.
    stale = _fake_item(
        DashboardPeriod.MONTHLY,
        [_fake_submission(last_month, SubmissionStatus.APPROVED)],
    )
    assert svc.is_satisfied(stale) is False

    # Current cycle, but still a draft → keep nagging.
    draft = _fake_item(
        DashboardPeriod.MONTHLY,
        [_fake_submission(now, SubmissionStatus.ANALYSED)],
    )
    assert svc.is_satisfied(draft) is False

    done = _fake_item(
        DashboardPeriod.MONTHLY,
        [_fake_submission(now, SubmissionStatus.APPROVED)],
    )
    assert svc.is_satisfied(done) is True


# ── whole-workbook extraction (pure) ────────────────────────────────────────


def _workbook_bytes(sheets: dict[str, list[list]]) -> bytes:
    import io

    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(title=name)
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_workbook_to_text_covers_every_sheet_and_row():
    """The prompt must see the whole file — every sheet, every row, not just
    the largest sheet the chart parser picks."""
    from app.domains.dashboard_files.excel_text import workbook_to_text

    data = _workbook_bytes({
        "Savdo": [["Oy", "Reja", "Fakt"], ["Yanvar", 100, 90], ["Fevral", 120, 135]],
        "Izoh": [["Manba"], ["Buxgalteriya"]],
    })
    out = workbook_to_text(data)

    assert out["sheet_names"] == ["Savdo", "Izoh"]
    assert out["total_rows"] == 5
    assert out["truncated"] is False
    assert "### VARAQ: Savdo" in out["text"]
    assert "### VARAQ: Izoh" in out["text"]
    # Last row of the second sheet is present — nothing was sampled away.
    assert "Buxgalteriya" in out["text"]
    assert "Fevral,120,135" in out["text"]


def test_workbook_to_text_ignores_hidden_sheets():
    import io
    from openpyxl import Workbook
    from app.domains.dashboard_files.excel_text import workbook_to_text

    workbook = Workbook()
    visible = workbook.active
    visible.title = "Visible"
    visible.append(["Hudud", "Qiymat"])
    visible.append(["A", 10])
    hidden = workbook.create_sheet("Hidden")
    hidden.sheet_state = "hidden"
    hidden.append(["Maxfiy", "Qiymat"])
    hidden.append(["X", 999])
    payload = io.BytesIO()
    workbook.save(payload)

    out = workbook_to_text(payload.getvalue())
    assert out["sheet_names"] == ["Visible"]
    assert "Hidden" not in out["text"]
    assert "999" not in out["text"]


def test_workbook_to_text_flags_truncation_instead_of_silently_cutting():
    from app.domains.dashboard_files.excel_text import workbook_to_text

    data = _workbook_bytes({
        "Katta": [["Kod", "Qiymat"]] + [[f"K{i}", i] for i in range(500)],
    })
    out = workbook_to_text(data, max_chars=200)

    assert out["truncated"] is True
    assert out["total_rows"] < 501


def test_workbook_to_text_skips_blank_rows_and_iso_formats_dates():
    from datetime import date

    from app.domains.dashboard_files.excel_text import workbook_to_text

    data = _workbook_bytes({
        "Sana": [["Kun", "Son"], [date(2026, 8, 3), 5], [None, None], ["", 7]],
    })
    out = workbook_to_text(data)

    assert "2026-08-03,5" in out["text"]
    # The all-empty row is gone; the one with a real value survives.
    assert out["total_rows"] == 3


def test_prompt_carries_only_instructions_and_the_sheet():
    """Exactly three things reach the model. Catalogue metadata (item title,
    period, category, submission title) is deliberately excluded."""
    from app.domains.dashboard_files.analysis import build_prompt
    from app.domains.dashboard_files.excel_text import workbook_to_text

    workbook = workbook_to_text(
        _workbook_bytes({"S": [["Oy", "Fakt"], ["Yanvar", 90]]})
    )
    prompt = build_prompt(
        admin_prompt="Rejadan chetlanishni ko'rsat",
        user_prompt="Filiallarni alohida yoz",
        workbook=workbook,
    )

    assert "Rejadan chetlanishni ko'rsat" in prompt
    assert "Filiallarni alohida yoz" in prompt
    assert "Yanvar,90" in prompt
    # No truncation warning for a small file.
    assert "DIQQAT" not in prompt
    for dropped in ("TOPSHIRIQ NOMI", "DAVR:", "KATEGORIYA", "HISOBOT SARLAVHASI"):
        assert dropped not in prompt


def test_prompt_omits_the_employee_block_when_no_extra_instruction():
    from app.domains.dashboard_files.analysis import build_prompt
    from app.domains.dashboard_files.excel_text import workbook_to_text

    workbook = workbook_to_text(_workbook_bytes({"S": [["Oy"], ["Yanvar"]]}))
    prompt = build_prompt(
        admin_prompt="Xulosa yoz", user_prompt=None, workbook=workbook
    )

    assert "XODIM QO'SHIMCHA KO'RSATMASI" not in prompt
    assert "ADMIN KO'RSATMASI" in prompt


# ── ticket visibility (DB) ──────────────────────────────────────────────────


@pytest.fixture
async def seeded():
    """One categorised item and one uncategorised, each with an approved
    summary, plus a draft that must never surface."""
    user_id = uuid.uuid4()
    category_id = uuid.uuid4()
    plain_id, filed_id = uuid.uuid4(), uuid.uuid4()

    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=user_id,
                username=f"df_{user_id.hex[:6]}",
                email=f"df_{user_id.hex[:6]}@t.test",
                full_name="Xodim",
                hashed_password="x",
                role=Role.XODIM,
                score=0,
            )
        )
        # Flush the user first — SQLAlchemy has no FK ordering between two
        # unrelated objects added in the same unit of work.
        await db.flush()
        db.add(
            DashboardItemCategory(
                id=category_id, name=f"DF_CAT_{category_id.hex[:6]}", created_by=user_id
            )
        )
        await db.flush()

        db.add_all([
            DashboardItem(
                id=plain_id,
                title="Kategoriyasiz topshiriq",
                category_id=None,
                assignee_id=user_id,
                period=DashboardPeriod.MONTHLY,
                prompt_text="Xulosa yoz",
            ),
            DashboardItem(
                id=filed_id,
                title="Kategoriyali topshiriq",
                category_id=category_id,
                assignee_id=user_id,
                period=DashboardPeriod.MONTHLY,
                prompt_text="Xulosa yoz",
            ),
        ])
        await db.flush()

        now = datetime.now(timezone.utc)
        db.add_all([
            DashboardSubmission(
                item_id=plain_id,
                author_id=user_id,
                title="Kategoriyasiz xulosa",
                minio_key="k1",
                filename="a.xlsx",
                size_bytes=1,
                summary_text="Birinchi xulosa",
                status=SubmissionStatus.APPROVED,
                approved_at=now,
            ),
            DashboardSubmission(
                item_id=filed_id,
                author_id=user_id,
                title="Kategoriyali xulosa",
                minio_key="k2",
                filename="b.xlsx",
                size_bytes=1,
                summary_text="Ikkinchi xulosa",
                status=SubmissionStatus.APPROVED,
                approved_at=now,
            ),
            DashboardSubmission(
                item_id=plain_id,
                author_id=user_id,
                title="Tasdiqlanmagan",
                minio_key="k3",
                filename="c.xlsx",
                size_bytes=1,
                summary_text="Hali tasdiqlanmagan",
                status=SubmissionStatus.ANALYSED,
            ),
        ])
        await db.commit()

    yield {"user": user_id, "category": category_id, "plain": plain_id, "filed": filed_id}

    async with AsyncSessionLocal() as db:
        await db.execute(
            delete(DashboardSubmission).where(
                DashboardSubmission.item_id.in_([plain_id, filed_id])
            )
        )
        await db.execute(delete(DashboardItem).where(DashboardItem.id.in_([plain_id, filed_id])))
        await db.execute(
            delete(DashboardItemCategory).where(DashboardItemCategory.id == category_id)
        )
        await db.execute(delete(User).where(User.id == user_id))
        await db.commit()


async def test_tickets_default_to_uncategorized_and_skip_drafts(seeded):
    async with AsyncSessionLocal() as db:
        rows = await svc.approved_tickets(db)

    titles = {submission.title for submission, _ in rows}
    assert "Kategoriyasiz xulosa" in titles
    assert "Kategoriyali xulosa" not in titles
    # Draft summaries are invisible regardless of category.
    assert "Tasdiqlanmagan" not in titles


async def test_tickets_can_be_filtered_by_category(seeded):
    async with AsyncSessionLocal() as db:
        rows = await svc.approved_tickets(db, category_id=seeded["category"])

    titles = {submission.title for submission, _ in rows}
    assert titles == {"Kategoriyali xulosa"}


async def test_tickets_all_categories_returns_both(seeded):
    async with AsyncSessionLocal() as db:
        rows = await svc.approved_tickets(db, uncategorized=False)

    titles = {submission.title for submission, _ in rows}
    assert {"Kategoriyasiz xulosa", "Kategoriyali xulosa"} <= titles


async def test_ticket_category_counts_include_the_uncategorized_bucket(seeded):
    """The dashboard tiles come from this. An item with no category still
    produces summaries, so it needs a tile of its own under a null id."""
    async with AsyncSessionLocal() as db:
        rows = await svc.ticket_category_counts(db)

    by_id = {category_id: (name, count) for category_id, name, count in rows}

    assert by_id[seeded["category"]][1] == 1
    # Null bucket: at least this fixture's one approved summary (the second is
    # still a draft). Not an exact count — the bucket is global and the dev DB
    # this runs against holds real uncategorised items too, so pinning the
    # number would make the test fail on someone else's data rather than on a
    # regression. The per-category count above is exact because the fixture
    # mints its own category.
    assert None in by_id
    assert by_id[None][0] == "Kategoriyasiz"
    assert by_id[None][1] >= 1


async def test_ticket_carries_the_uploaded_filename(seeded):
    """The ticket offers the sheet for download, so the name and size have to
    survive the join."""
    async with AsyncSessionLocal() as db:
        rows = await svc.approved_tickets(db, category_id=seeded["category"])

    assert len(rows) == 1
    submission, _item = rows[0]
    assert submission.filename == "b.xlsx"
    assert submission.size_bytes == 1


async def test_current_submission_picks_the_newest_in_the_window(seeded):
    """The relationship is ordered created_at DESC, so a later draft shadows an
    earlier approval — which is what the employee is editing."""
    async with AsyncSessionLocal() as db:
        item = await svc.get_item(db, seeded["plain"])
        assert item is not None
        current = svc.current_submission(item)

    assert current is not None
    assert current.item_id == seeded["plain"]


async def test_approve_persists_status_and_silences_the_nag(seeded):
    """Regression: approving used to be silently discarded, because the handler
    re-read the item with populate_existing=True and overwrote the pending
    status change with the row still on disk."""
    from httpx import ASGITransport, AsyncClient

    from app.domains.auth.deps import get_current_user
    from app.main import app

    async with AsyncSessionLocal() as db:
        submission_id = await db.scalar(
            select(DashboardSubmission.id).where(
                DashboardSubmission.item_id == seeded["plain"],
                DashboardSubmission.status == SubmissionStatus.ANALYSED,
            )
        )
        user = await db.get(User, seeded["user"])

    app.dependency_overrides[get_current_user] = lambda: user
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            res = await client.post(
                f"/v1/dashboard-files/submissions/{submission_id}/approve"
            )
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert res.status_code == 200
    assert res.json()["status"] == "approved"
    assert res.json()["approved_at"] is not None

    async with AsyncSessionLocal() as db:
        stored = await db.get(DashboardSubmission, submission_id)
        await db.refresh(stored)
        item = await db.get(DashboardItem, seeded["plain"])
        await db.refresh(item)

    assert stored.status is SubmissionStatus.APPROVED
    # Cycle answered — the next warning belongs to the next fixed occurrence.
    assert item.next_notify_at == svc.first_notify_at(item.cycle_due_at)
    assert item.next_notify_at > datetime.now(timezone.utc)


async def test_creating_an_item_notifies_the_assignee(seeded):
    """Dashboard assignment is Telegram-only; no in-app row is created."""
    from httpx import ASGITransport, AsyncClient

    from app.domains.auth.deps import get_current_user
    from app.domains.notifications.models import Notification, NotificationType
    from app.main import app

    # A real SUPER_ADMIN rather than a dependency override: require_permission
    # builds a fresh closure per call, so it cannot be keyed in
    # dependency_overrides — but the permission service short-circuits on the
    # super-admin role before it ever reads the DB catalogue.
    admin_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=admin_id,
                username=f"dfa_{admin_id.hex[:6]}",
                email=f"dfa_{admin_id.hex[:6]}@t.test",
                full_name="Admin",
                hashed_password="x",
                role=Role.SUPER_ADMIN,
                score=0,
            )
        )
        await db.commit()
        actor = await db.get(User, admin_id)

    app.dependency_overrides[get_current_user] = lambda: actor
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            res = await client.post(
                "/v1/dashboard-files/items",
                data={
                    "title": "Bildirishnoma testi",
                    "assignee_id": str(seeded["user"]),
                    "period": "monthly",
                    "prompt_text": "Xulosa yoz",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 201, res.text
    created_id = uuid.UUID(res.json()["id"])

    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(Notification).where(
                    Notification.user_id == seeded["user"],
                    Notification.type == NotificationType.DASHBOARD_ITEM_DUE,
                )
            )
        ).scalars().all()

        stored = await db.get(DashboardItem, created_id)
        next_at = stored.next_notify_at
        cycle_due_at = stored.cycle_due_at
        await db.execute(delete(Notification).where(Notification.user_id == seeded["user"]))
        await db.execute(delete(DashboardItem).where(DashboardItem.id == created_id))
        await db.execute(delete(User).where(User.id == admin_id))
        await db.commit()

    assert rows == []
    # The scheduled follow-up is 19:00 (or 21:00 if 19:00 already passed).
    assert next_at == svc.first_notify_at(cycle_due_at)


async def test_item_survives_category_deletion(seeded):
    """SET NULL, not CASCADE — deleting a category must not delete the work."""
    async with AsyncSessionLocal() as db:
        await db.execute(
            delete(DashboardItemCategory).where(
                DashboardItemCategory.id == seeded["category"]
            )
        )
        await db.commit()

        still_there = await db.scalar(
            select(DashboardItem.category_id).where(DashboardItem.id == seeded["filed"])
        )

    assert still_there is None


async def test_pending_items_skip_the_ones_already_approved(seeded):
    """What the Telegram bot lists under "Topshiriqlarim".

    Both seeded items carry an approved summary for the current cycle, so only
    the freshly added, unanswered one is still owed.
    """
    open_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            DashboardItem(
                id=open_id,
                title="Javobsiz topshiriq",
                assignee_id=seeded["user"],
                period=DashboardPeriod.MONTHLY,
                prompt_text="Xulosa yoz",
            )
        )
        await db.commit()

    try:
        async with AsyncSessionLocal() as db:
            pending = await svc.pending_items_for(db, seeded["user"])
        assert [item.id for item in pending] == [open_id]
    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(delete(DashboardItem).where(DashboardItem.id == open_id))
            await db.commit()


async def test_pending_items_ignore_deactivated_ones(seeded):
    """An admin switching an item off takes it out of the employee's list."""
    off_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            DashboardItem(
                id=off_id,
                title="O'chirilgan topshiriq",
                assignee_id=seeded["user"],
                period=DashboardPeriod.MONTHLY,
                prompt_text="Xulosa yoz",
                is_active=False,
            )
        )
        await db.commit()

    try:
        async with AsyncSessionLocal() as db:
            pending = await svc.pending_items_for(db, seeded["user"])
        assert pending == []
    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(delete(DashboardItem).where(DashboardItem.id == off_id))
            await db.commit()


def test_dashboard_row_carries_cadence_and_time_left():
    """The bot's list line — cadence and remaining time, not a raw enum."""
    from app.domains.telegram import format as fmt

    now = datetime(2026, 8, 3, 10, 0, tzinfo=timezone.utc)
    item = SimpleNamespace(title="Oylik savdo", period=DashboardPeriod.MONTHLY)
    row = fmt.dashboard_row(item, datetime(2026, 9, 1, tzinfo=timezone.utc), 3, now=now)

    assert "<b>3.</b>" in row
    assert "Oylik savdo" in row
    assert "har oy" in row
    assert "kun qoldi" in row


# ── dashboard (raqamli ko'rinish) ────────────────────────────────────────────
#
# Bu bloklar butunlay sof funksiyalar: LLM ham, baza ham kerak emas. Asosiy
# talab — raqam HAR DOIM jadvaldan hisoblanishi va AI aytgan mavjud bo'lmagan
# ustun dashboardga tusha olmasligi.


def _parsed_sheet():
    return {
        "sheet_name": "Hisobot",
        "row_count": 4,
        "columns": [
            {"name": "Hudud", "type": "text"},
            {"name": "Reja", "type": "number"},
            {"name": "Fakt", "type": "number"},
        ],
        "rows": [
            {"Hudud": "Chirchiq", "Reja": 300_000_000_000, "Fakt": 280_000_000_000},
            {"Hudud": "Bekobod", "Reja": 120_000_000, "Fakt": 150_000_000},
            {"Hudud": "Angren", "Reja": 4_500_000, "Fakt": 1_200_000},
            {"Hudud": "Chirchiq", "Reja": 120_000_000, "Fakt": 20_000_000},
        ],
    }


def test_dashboard_computes_kpis_from_the_sheet():
    from app.domains.dashboard_files import dashboard as dash

    spec = {
        "kpis": [
            {"label": "Reja", "column": "Reja", "aggregate": "sum", "unit": "so'm", "tone": "primary"},
            {"label": "O'rtacha fakt", "column": "Fakt", "aggregate": "avg", "unit": "", "tone": "info"},
            {"label": "Qatorlar", "column": "Hudud", "aggregate": "count", "unit": "ta", "tone": "success"},
        ],
        "highlights": [],
    }
    out = dash.compute(spec, _parsed_sheet())

    assert [k["value"] for k in out["kpis"]] == [
        300_000_000_000 + 120_000_000 + 4_500_000 + 120_000_000,
        (280_000_000_000 + 150_000_000 + 1_200_000 + 20_000_000) / 4,
        4.0,
    ]
    assert out["kpis"][0]["unit"] == "so'm"
    assert out["row_count"] == 4


def test_decimal_places_reach_every_numeric_dashboard_block():
    """Ko'rsatish aniqligi hisoblashda yo'qolmaydi va har blokka yetib boradi."""
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "Aniqlik",
        "row_count": 2,
        "columns": [
            {"name": "Hudud", "type": "text"},
            {"name": "Qiymat", "type": "number"},
        ],
        "rows": [
            {"Hudud": "A", "Qiymat": 1.23456},
            {"Hudud": "B", "Qiymat": 2.34567},
        ],
    }
    raw = {
        "kpis": [{
            "label": "Jami",
            "column": "Qiymat",
            "aggregate": "sum",
            "decimal_places": 3,
        }],
        "highlights": [{
            "title": "Reyting",
            "category_column": "Hudud",
            "value_column": "Qiymat",
            "aggregate": "sum",
            "direction": "best",
            "decimal_places": 4,
        }],
        "charts": [{
            "title": "Diagramma",
            "type": "bar",
            "x_column": "Hudud",
            "y_columns": ["Qiymat"],
            "aggregate": "sum",
            "decimal_places": 2,
        }],
        "tables": [{
            "title": "Mini jadval",
            "columns": [
                {"column": "Hudud"},
                {"column": "Qiymat", "decimal_places": 5},
            ],
        }],
    }

    spec, rejects = dash.validate_spec(raw, parsed)
    assert rejects == []
    assert spec["kpis"][0]["decimal_places"] == 3
    assert spec["highlights"][0]["decimal_places"] == 4
    assert spec["charts"][0]["decimal_places"] == 2
    assert [c["decimal_places"] for c in spec["tables"][0]["columns"]] == [None, 5]

    out = dash.compute(spec, parsed)
    assert out["kpis"][0]["value"] == pytest.approx(3.58023)
    assert out["kpis"][0]["decimal_places"] == 3
    assert out["highlights"][0]["decimal_places"] == 4
    assert out["charts"][0]["decimal_places"] == 2
    assert [c["decimal_places"] for c in out["tables"][0]["columns"]] == [None, 5]
    # Backend 2 xonaga oldindan kesmaydi; 5 xona frontendgacha saqlanadi.
    assert out["tables"][0]["rows"][0]["values"]["Qiymat"] == 1.23456


def test_dashboard_highlights_group_and_rank_both_directions():
    from app.domains.dashboard_files import dashboard as dash

    base = {
        "category_column": "Hudud",
        "value_column": "Reja",
        "aggregate": "sum",
        "unit": "",
    }
    out = dash.compute(
        {
            "kpis": [],
            "highlights": [
                {**base, "title": "Eng yuqori", "direction": "best"},
                {**base, "title": "Eng past", "direction": "worst"},
            ],
        },
        _parsed_sheet(),
    )

    best, worst = out["highlights"]
    # Chirchiq ikki qatorda kelgan — yig'indi bo'yicha birlashadi.
    assert best["items"][0] == {"name": "Chirchiq", "value": 300_120_000_000.0}
    assert worst["items"][0] == {"name": "Angren", "value": 4_500_000.0}
    assert [i["name"] for i in best["items"]] == list(
        reversed([i["name"] for i in worst["items"]])
    )


def test_dashboard_banner_computes_totals_sectors_and_low_regions():
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "yanvar-iyul",
        "columns": [
            {"name": "№", "type": "number"}, {"name": "Hudud", "type": "text"},
            {"name": "Jami reja", "type": "number"}, {"name": "Jami amalda", "type": "number"},
            {"name": "Jami foiz", "type": "number", "percent_format": True},
            {"name": "Invest reja", "type": "number"}, {"name": "Invest amalda", "type": "number"},
            {"name": "Invest foiz", "type": "number", "percent_format": True},
        ],
        "rows": [
            {"№": "Toshkent viloyati", "Hudud": None, "Jami reja": 100, "Jami amalda": 115,
             "Jami foiz": 1.15, "Invest reja": 40, "Invest amalda": 50, "Invest foiz": 1.25},
            {"№": 1, "Hudud": "A", "Jami reja": 20, "Jami amalda": 10, "Jami foiz": .5},
            {"№": 2, "Hudud": "B", "Jami reja": 5, "Jami amalda": 27, "Jami foiz": .9},
            {"№": 3, "Hudud": "C", "Jami reja": 50, "Jami amalda": 78, "Jami foiz": 1.56},
        ],
    }
    raw = {"banners": [{
        "title": "Yil boshidan", "sheet": "yanvar-iyul", "total_row_column": "№",
        "total_row_value": "Toshkent viloyati", "plan_column": "Jami reja",
        "fact_column": "Jami amalda", "percent_column": "Jami foiz",
        "sectors": [{"label": "Investitsiya", "plan_column": "Invest reja",
                     "fact_column": "Invest amalda", "percent_column": "Invest foiz"}],
        "region_column": "Hudud", "region_plan_column": "Jami reja",
        "region_fact_column": "Jami amalda", "region_percent_column": "Jami foiz",
        "region_limit": 2, "unit": "ta",
    }]}

    spec, rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert rejects == []
    assert spec["banners"][0]["row_count"] == 1
    banner = dash.compute(spec, parsed)["banners"][0]
    assert banner["row_count"] == 1
    assert banner["totals"] == {"plan": 100.0, "fact": 115.0, "percent": 1.15, "difference": 15.0}
    assert banner["columns"] == [
        {"key": "percent", "label": "Foizda"},
        {"key": "plan", "label": "Reja"},
        {"key": "fact", "label": "Amalda"},
        {"key": "difference", "label": "Farq"},
    ]
    assert banner["sectors"][0]["difference"] == 10.0
    assert banner["rank_by"] == "percent"
    assert [row["name"] for row in banner["regions"]] == ["A", "B"]

    # Eski bannerda admin tanlagan rank_by avtomatik prioritetdan ustun.
    raw["banners"][0]["rank_by"] = "plan"
    plan_spec, plan_rejects = dash.validate_spec(raw, parsed, trusted=True)
    assert plan_rejects == []
    plan_banner = dash.compute(plan_spec, parsed)["banners"][0]
    assert plan_banner["rank_by"] == "plan"
    assert [row["name"] for row in plan_banner["regions"]] == ["B", "A"]


def test_dashboard_banner_keeps_requested_column_subset_order_and_labels():
    from app.domains.dashboard_files import dashboard as dash
    from app.domains.dashboard_files.schemas import ReportDashboardSpec

    parsed = {
        "sheet_name": "iyul",
        "columns": [
            {"name": "Nomi", "type": "text"},
            {"name": "Reja", "type": "number"},
            {"name": "Amalda", "type": "number"},
            {"name": "Foiz", "type": "number"},
        ],
        "rows": [
            {"Nomi": "Toshkent viloyati", "Reja": 10, "Amalda": 8, "Foiz": 80},
            {"Nomi": "A", "Reja": 5, "Amalda": 3, "Foiz": 60},
        ],
    }
    requested_columns = [
        {"key": "fact", "label": "Bajarildi"},
        {"key": "difference", "label": "Rejadan farqi"},
        {"key": "plan", "label": "Tasdiqlangan reja"},
    ]
    raw = {"banners": [{
        "title": "Iyul", "sheet": "iyul", "total_row_column": "Nomi",
        "total_row_value": "Toshkent viloyati", "plan_column": "Reja",
        "fact_column": "Amalda", "percent_column": "Foiz",
        "row_count": 3,
        "columns": requested_columns,
        "sectors": [{"label": "Jami", "plan_column": "Reja",
                     "fact_column": "Amalda", "percent_column": "Foiz"}],
        "region_column": "Nomi", "region_plan_column": "Reja",
        "region_fact_column": "Amalda", "region_percent_column": "Foiz",
    }]}

    spec, rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert rejects == []
    assert spec["banners"][0]["row_count"] == 3
    ReportDashboardSpec.model_validate(spec)
    assert spec["banners"][0]["columns"] == requested_columns
    banner = dash.compute(spec, parsed)["banners"][0]
    assert banner["row_count"] == 3
    assert banner["columns"] == requested_columns
    assert banner["rank_by"] == "fact"


def test_banner_sector_title_and_column_selection_are_validated_and_computed():
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "S",
        "columns": [
            {"name": "Nomi", "type": "text"},
            {"name": "Reja", "type": "number"},
            {"name": "Amalda", "type": "number"},
        ],
        "rows": [{"Nomi": "JAMI", "Reja": 20, "Amalda": 15}],
    }
    raw = {"banners": [{
        "title": "Davr", "sheet": "S", "total_row_column": "Nomi",
        "total_row_value": "JAMI", "plan_column": "Reja", "fact_column": "Amalda",
        "columns": [
            {"key": "jami_reja", "label": "Reja", "column": "Reja"},
            {"key": "jami_xizmat", "label": "Xizmat", "column": "Amalda"},
        ],
        "sectors_title": "Xizmatlar kesimida",
        "sector_columns": ["jami_xizmat", "mavjud_emas", "jami_xizmat"],
        "sectors": [{"label": "Xizmat", "fact_column": "Amalda", "values": {"jami_xizmat": "Amalda"}}],
    }]}

    spec, rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert rejects == []
    saved = spec["banners"][0]
    assert saved["sectors_title"] == "Xizmatlar kesimida"
    assert saved["sector_columns"] == ["jami_xizmat"]
    banner = dash.compute(spec, parsed)["banners"][0]
    assert banner["sectors_title"] == "Xizmatlar kesimida"
    assert banner["sector_columns"] == ["jami_xizmat"]

    legacy, legacy_rejects = dash.validate_spec(
        {"banners": [{key: value for key, value in raw["banners"][0].items() if key not in {"sectors_title", "sector_columns"}}]},
        parsed,
        trusted=False,
    )
    assert legacy_rejects == []
    assert legacy["banners"][0]["sectors_title"] == "Sohalar kesimida"
    assert legacy["banners"][0]["sector_columns"] is None


def test_banner_uses_multiple_sheets_optional_filtered_table_and_display_settings():
    from app.domains.dashboard_files import dashboard as dash
    from app.domains.dashboard_files.schemas import ReportDashboardSpec

    parsed = {"sheets": [
        {
            "sheet_name": "Asosiy",
            "columns": [
                {"name": "Nomi", "type": "text"},
                {"name": "Reja", "type": "number"},
                {"name": "Amalda", "type": "number"},
            ],
            "rows": [{"Nomi": "Toshkent viloyati", "Reja": 100, "Amalda": 110}],
        },
        {
            "sheet_name": "Sohalar",
            "columns": [
                {"name": "Nomi", "type": "text"},
                {"name": "Reja", "type": "number"},
                {"name": "Amalda", "type": "number"},
            ],
            "rows": [{"Nomi": "JAMI", "Reja": 40, "Amalda": 50}],
        },
        {
            "sheet_name": "Hududlar",
            "columns": [
                {"name": "Hudud", "type": "text"},
                {"name": "Reja", "type": "number"},
                {"name": "Amalda", "type": "number"},
                {"name": "Foiz", "type": "number", "percent_format": True},
            ],
            "rows": [
                {"Hudud": "Past", "Reja": 100, "Amalda": 90, "Foiz": .9},
                {"Hudud": "Yuqori 2", "Reja": 100, "Amalda": 130, "Foiz": 1.2},
                {"Hudud": "Yuqori 1", "Reja": 100, "Amalda": 120, "Foiz": 1.1},
            ],
        },
    ]}
    raw = {"banners": [{
        "title": "Ko'p varaq", "sheet": "Asosiy",
        "total_row_column": "Nomi", "total_row_value": "Toshkent viloyati",
        "plan_column": "Reja", "fact_column": "Amalda",
        "columns": [{"key": "fact", "label": "Natija"}],
        "value_font_size": 34, "value_font_weight": "bold",
        "label_position": "top", "label_font_size": 12,
        "sectors": [{
            "label": "Bandlik", "sheet": "Sohalar",
            "row_column": "Nomi", "row_value": "JAMI",
            "plan_column": "Reja", "fact_column": "Amalda",
        }],
        "mini_table": {
            "title": "100 foizdan yuqori", "sheet": "Hududlar",
            "columns": [
                {"column": "Hudud", "label": "Hudud"},
                {"column": "Reja", "label": "Reja"},
                {"column": "Amalda", "label": "Amalda"},
                {"column": "Foiz", "label": "Foiz", "unit": "%"},
                {"column": "__difference__", "calculation": "difference",
                 "plan_column": "Reja", "fact_column": "Amalda", "label": "Farq"},
            ],
            "sort_by": "Foiz", "direction": "worst", "aggregate": "sum",
            "limit": 10,
            "filters": [{"column": "Foiz", "operator": "gt", "value": 100}],
        },
    }]}

    spec, rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert rejects == []
    ReportDashboardSpec.model_validate(spec)
    saved = spec["banners"][0]
    assert saved["mini_table"]["filters"][0]["value"] == 100.0
    assert saved["sectors"][0]["sheet"] == "Sohalar"
    banner = dash.compute(spec, parsed)["banners"][0]
    assert banner["sectors"][0]["fact"] == 50.0
    assert banner["sectors"][0]["sheet"] == "Sohalar"
    assert banner["value_font_size"] == 34
    assert banner["value_font_weight"] == "bold"
    assert banner["label_position"] == "top"
    assert [row["name"] for row in banner["mini_table"]["rows"]] == ["Yuqori 1", "Yuqori 2"]
    assert [row["values"]["__difference__"] for row in banner["mini_table"]["rows"]] == [20.0, 30.0]

    raw["banners"][0]["mini_table"]["title"] = "100 foizdan past"
    raw["banners"][0]["mini_table"]["filters"] = [
        {"column": "Foiz", "operator": "lt", "value": 100}
    ]
    below_spec, below_rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert below_rejects == []
    below = dash.compute(below_spec, parsed)["banners"][0]["mini_table"]
    assert [row["name"] for row in below["rows"]] == ["Past"]

    raw["banners"][0]["mini_table"]["filters"][0]["value"] = 0
    empty_spec, _ = dash.validate_spec(raw, parsed, trusted=False)
    empty_table = dash.compute(empty_spec, parsed)["banners"][0]["mini_table"]
    assert empty_table is not None
    assert empty_table["rows"] == []


def test_banner_mini_table_is_optional():
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "S",
        "columns": [
            {"name": "Nomi", "type": "text"},
            {"name": "Fakt", "type": "number"},
        ],
        "rows": [{"Nomi": "JAMI", "Fakt": 7}],
    }
    raw = {"banners": [{
        "title": "Jadvalsiz", "sheet": "S", "total_row_column": "Nomi",
        "total_row_value": "JAMI", "fact_column": "Fakt",
        "columns": [{"key": "fact", "label": "Amalda"}],
        "sectors": [{"label": "Jami", "sheet": "S", "row_column": "Nomi",
                     "row_value": "JAMI", "fact_column": "Fakt"}],
        "mini_table": None,
    }]}

    spec, rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert rejects == []
    assert spec["banners"][0]["mini_table"] is None
    assert dash.compute(spec, parsed)["banners"][0]["mini_table"] is None


def test_banner_rejects_an_explicit_invalid_mini_table():
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "S",
        "columns": [{"name": "Nomi", "type": "text"}, {"name": "Fakt", "type": "number"}],
        "rows": [{"Nomi": "JAMI", "Fakt": 7}],
    }
    raw = {"banners": [{
        "title": "Noto'g'ri jadval", "sheet": "S", "total_row_column": "Nomi",
        "total_row_value": "JAMI", "fact_column": "Fakt",
        "columns": [{"key": "fact", "label": "Amalda"}],
        "sectors": [{"label": "Jami", "fact_column": "Fakt"}],
        "mini_table": {"title": "X", "sheet": "S", "columns": [{"column": "Nomi"}]},
    }]}

    spec, rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert spec["banners"] == []
    assert any("mini jadvali yaroqsiz" in reason for reason in rejects)


def test_table_filters_support_text_equality_inequality_contains_and_and_logic():
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "S",
        "columns": [
            {"name": "Hudud", "type": "text"},
            {"name": "Toifa", "type": "text"},
            {"name": "Foiz", "type": "number"},
        ],
        "rows": [
            {"Hudud": "Chirchiq shahri", "Toifa": "A", "Foiz": 120},
            {"Hudud": "Bekobod shahri", "Toifa": "A", "Foiz": 110},
            {"Hudud": "Chirchiq tumani", "Toifa": "B", "Foiz": 130},
        ],
    }
    base = {
        "title": "Filtr", "sheet": "S",
        "columns": [{"column": "Hudud"}, {"column": "Toifa"}, {"column": "Foiz"}],
        "sort_by": "Foiz", "direction": "best", "aggregate": "sum", "limit": 10,
    }

    raw = {"tables": [{**base, "filters": [
        {"column": "Hudud", "operator": "contains", "value": "chirchiq"},
        {"column": "Toifa", "operator": "eq", "value": "A"},
        {"column": "Hudud", "operator": "ne", "value": "Chirchiq tumani"},
        {"column": "Foiz", "operator": "gte", "value": 115},
    ]}]}
    spec, rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert rejects == []
    table = dash.compute(spec, parsed)["tables"][0]
    assert [row["name"] for row in table["rows"]] == ["Chirchiq shahri"]


def test_table_include_rows_keeps_exact_prompted_excel_rows():
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "Hududlar",
        "columns": [
            {"name": "Hudud", "type": "text"},
            {"name": "Reja", "type": "number"},
            {"name": "Amalda", "type": "number"},
        ],
        "rows": [
            {"Hudud": "JAMI", "Reja": 100, "Amalda": 90},
            {"Hudud": "Chirchiq", "Reja": 30, "Amalda": 25},
            {"Hudud": "Bekobod", "Reja": 20, "Amalda": 18},
            {"Hudud": "Olmaliq", "Reja": 50, "Amalda": 47},
        ],
    }
    raw = {"tables": [{
        "title": "Tanlangan hududlar", "sheet": "Hududlar",
        "columns": [{"column": "Hudud"}, {"column": "Reja"}, {"column": "Amalda"}],
        "include_rows": ["bekobod", "Chirchiq", "JAMI"],
        "aggregate": "sum", "direction": "best", "limit": 1,
    }]}

    spec, rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert rejects == []
    assert spec["tables"][0]["include_rows"] == ["Bekobod", "Chirchiq", "JAMI"]
    rows = dash.compute(spec, parsed)["tables"][0]["rows"]
    assert [row["name"] for row in rows] == ["JAMI", "Chirchiq", "Bekobod"]
    assert rows[1]["values"] == {"Reja": 30, "Amalda": 25}


def test_stale_table_include_rows_do_not_reject_dashboard_generation():
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "Yangi varaq",
        "columns": [{"name": "Hudud", "type": "text"}, {"name": "Fakt", "type": "number"}],
        "rows": [{"Hudud": "Yangiyo‘l", "Fakt": 8}],
    }
    spec, rejects = dash.validate_spec({"tables": [{
        "title": "Eski tanlov", "sheet": "Yangi varaq",
        "columns": [{"column": "Hudud"}, {"column": "Fakt"}],
        "include_rows": ["Eski fayldagi qator"],
    }]}, parsed, trusted=False)

    assert rejects == []
    assert spec["tables"][0]["include_rows"] == []
    assert dash.compute(spec, parsed)["tables"][0]["rows"][0]["name"] == "Yangiyo‘l"


async def test_prompt_rows_reject_wrong_ai_table_and_use_exact_excel_fallback(monkeypatch):
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "Hududlar",
        "columns": [
            {"name": "Hudud", "type": "text"},
            {"name": "Reja", "type": "number"},
            {"name": "Amalda", "type": "number"},
        ],
        "rows": [
            {"Hudud": "Chirchiq", "Reja": 30, "Amalda": 25},
            {"Hudud": "Bekobod", "Reja": 20, "Amalda": 18},
            {"Hudud": "Olmaliq", "Reja": 50, "Amalda": 47},
        ],
    }
    wrong_but_valid = {
        "tables": [{
            "title": "Boshqa hudud", "sheet": "Hududlar",
            "columns": [{"column": "Hudud"}, {"column": "Reja"}],
            "aggregate": "sum", "direction": "best", "limit": 5,
        }],
    }
    monkeypatch.setattr(dash, "_call_openai", lambda _system, _message: wrong_but_valid)

    spec, error = await dash.generate_spec(
        title="T", admin_prompt="", user_prompt="Chirchiq va Bekobod qatorlarini Reja va Amalda ustunlari bilan chiqar",
        parsed=parsed,
    )

    assert error and "aniq Excel ma'lumotlarini" in error
    table = spec["tables"][0]
    assert table["include_rows"] == ["Chirchiq", "Bekobod"]
    assert [column["column"] for column in table["columns"]] == ["Hudud", "Reja", "Amalda"]
    assert [row["name"] for row in dash.compute(spec, parsed)["tables"][0]["rows"]] == ["Chirchiq", "Bekobod"]


async def test_banner_total_row_satisfies_prompt_evidence_without_forcing_table(monkeypatch):
    """``JAMI`` bannerning qator tanlovi; u alohida mini jadval talabi emas."""
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "Hisobot",
        "columns": [
            {"name": "Hudud", "type": "text"},
            {"name": "Fakt", "type": "number"},
        ],
        "rows": [
            {"Hudud": "JAMI", "Fakt": 30},
            {"Hudud": "Chirchiq", "Fakt": 20},
            {"Hudud": "Bekobod", "Fakt": 10},
        ],
    }
    raw = {"banners": [{
        "title": "Umumiy natija",
        "sheet": "Hisobot",
        "total_row_column": "Hudud",
        "total_row_value": "JAMI",
        "fact_column": "Fakt",
        "columns": [{
            "key": "fact", "label": "Amalda", "source": "excel",
            "sheet": "Hisobot", "row_column": "Hudud", "row_value": "JAMI",
            "column": "Fakt", "calculation": "source",
        }],
        "sectors": [],
        "mini_table": None,
    }]}
    calls = 0

    def _answer(_system, _message):
        nonlocal calls
        calls += 1
        return raw

    monkeypatch.setattr(dash, "_call_openai", _answer)

    spec, error = await dash.generate_spec(
        title="T",
        admin_prompt="JAMI qatoridan davr banneri chiqar",
        parsed=parsed,
    )

    assert error is None
    assert calls == 1
    assert spec["banners"][0]["total_row_value"] == "JAMI"
    assert spec["tables"] == []


def test_prompt_evidence_is_limited_to_the_mentioned_sheet():
    """Bir xil ``JAMI``/``Fakt`` boshqa varaqlardan soxta talab yaratmasin."""
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheets": [
            {
                "sheet_name": "Yanvar",
                "columns": [
                    {"name": "Hudud", "type": "text"},
                    {"name": "Fakt", "type": "number"},
                ],
                "rows": [{"Hudud": "JAMI", "Fakt": 10}],
            },
            {
                "sheet_name": "Fevral",
                "columns": [
                    {"name": "Hudud", "type": "text"},
                    {"name": "Fakt", "type": "number"},
                ],
                "rows": [{"Hudud": "JAMI", "Fakt": 20}],
            },
        ]
    }

    evidence = dash._prompt_evidence(
        "Yanvar varagidagi JAMI qatoridan Fakt ustunini ol",
        parsed,
    )

    assert evidence["sheets"] == ["Yanvar"]
    assert evidence["columns"] == {"Yanvar": ["Fakt"]}
    assert evidence["rows"] == {
        "Yanvar": {"column": "Hudud", "values": ["JAMI"]}
    }


async def test_banner_nested_mini_table_counts_as_requested_table(monkeypatch):
    """Banner ``mini_table``si bor javob ``tables bo'sh`` deb rad etilmasin."""
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "Hisobot",
        "columns": [
            {"name": "Hudud", "type": "text"},
            {"name": "Fakt", "type": "number"},
        ],
        "rows": [
            {"Hudud": "JAMI", "Fakt": 30},
            {"Hudud": "Chirchiq", "Fakt": 20},
            {"Hudud": "Bekobod", "Fakt": 10},
        ],
    }
    raw = {"banners": [{
        "title": "Umumiy natija",
        "sheet": "Hisobot",
        "total_row_column": "Hudud",
        "total_row_value": "JAMI",
        "fact_column": "Fakt",
        "columns": [{
            "key": "fact", "label": "Amalda", "source": "excel",
            "sheet": "Hisobot", "row_column": "Hudud", "row_value": "JAMI",
            "column": "Fakt", "calculation": "source",
        }],
        "sectors": [],
        "mini_table": {
            "title": "Hududlar",
            "sheet": "Hisobot",
            "columns": [{"column": "Hudud"}, {"column": "Fakt"}],
            "sort_by": "Fakt",
            "direction": "best",
            "aggregate": "sum",
            "limit": 2,
        },
    }]}
    calls = 0

    def _answer(_system, _message):
        nonlocal calls
        calls += 1
        return raw

    monkeypatch.setattr(dash, "_call_openai", _answer)

    spec, error = await dash.generate_spec(
        title="T",
        admin_prompt="JAMI qatoridan davr banneri va mini jadval ko'rinishida chiqar",
        parsed=parsed,
    )

    assert error is None
    assert calls == 1
    assert spec["banners"][0]["mini_table"] is not None
    assert spec["tables"] == []


def test_prompt_row_fallback_preserves_existing_table_and_kpi_selection():
    """Faqat unutilgan qator qo'shilsin; to'g'ri KPI/jadval yo'qolmasin."""
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "Hisobot",
        "columns": [
            {"name": "Hudud", "type": "text"},
            {"name": "Fakt", "type": "number"},
        ],
        "rows": [
            {"Hudud": "Chirchiq", "Fakt": 20},
            {"Hudud": "Bekobod", "Fakt": 10},
            {"Hudud": "Angren", "Fakt": 5},
        ],
    }
    existing_table = {
        "title": "Mavjud filtrlangan jadval",
        "sheet": "Hisobot",
        "columns": [{"column": "Hudud"}, {"column": "Fakt"}],
        "include_rows": ["Chirchiq"],
        "filters": [{"column": "Fakt", "operator": "gt", "value": 15}],
    }
    spec = {
        "banners": [],
        "kpis": [{
            "label": "Bekobod",
            "sheet": "Hisobot",
            "column": "Fakt",
            "aggregate": "first",
            "row_column": "Hudud",
            "row_value": "Bekobod",
        }],
        "highlights": [],
        "charts": [],
        "notes": [],
        "tables": [existing_table],
    }
    evidence = {
        "sheets": ["Hisobot"],
        "columns": {"Hisobot": ["Fakt"]},
        "rows": {
            "Hisobot": {
                "column": "Hudud",
                "values": ["Chirchiq", "Bekobod", "Angren"],
            }
        },
    }

    result = dash._with_prompt_evidence_fallback(spec, parsed, evidence)

    assert result["tables"][0]["include_rows"] == ["Angren"]
    assert result["tables"][1] is existing_table
    assert result["tables"][1]["filters"] == existing_table["filters"]


def test_mini_table_calculates_filters_and_sorts_by_difference():
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "Hududlar",
        "columns": [
            {"name": "Hudud", "type": "text"},
            {"name": "Reja", "type": "number"},
            {"name": "Amalda", "type": "number"},
        ],
        "rows": [
            {"Hudud": "A", "Reja": 60, "Amalda": 70},
            {"Hudud": "A", "Reja": 40, "Amalda": 60},
            {"Hudud": "B", "Reja": 100, "Amalda": 110},
            {"Hudud": "C", "Reja": 100, "Amalda": 160},
        ],
    }
    raw = {"tables": [{
        "title": "Farq bo'yicha", "sheet": "Hududlar",
        "columns": [
            {"column": "Hudud"}, {"column": "Reja"}, {"column": "Amalda"},
            {"column": "__difference__", "calculation": "difference",
             "plan_column": "Reja", "fact_column": "Amalda", "label": "Farq"},
        ],
        "sort_by": "__difference__", "direction": "worst", "aggregate": "sum",
        "limit": 10,
        "filters": [{"column": "__difference__", "operator": "gt", "value": 20}],
    }]}

    spec, rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert rejects == []
    table = dash.compute(spec, parsed)["tables"][0]
    assert table["sort_by"] == "__difference__"
    assert table["columns"][-1]["calculation"] == "difference"
    assert [row["name"] for row in table["rows"]] == ["A", "C"]
    assert [row["values"]["__difference__"] for row in table["rows"]] == [30.0, 60.0]

    # Count plan va faktni bir xil qatorlar soniga aylantirib Farqni 0
    # qilmasin; difference bor jadval xavfsiz sumga normallashadi.
    raw["tables"][0]["aggregate"] = "count"
    count_spec, count_rejects = dash.validate_spec(raw, parsed, trusted=True)
    assert count_rejects == []
    assert count_spec["tables"][0]["aggregate"] == "sum"
    count_table = dash.compute(count_spec, parsed)["tables"][0]
    assert [row["values"]["__difference__"] for row in count_table["rows"]] == [30.0, 60.0]


def test_dashboard_daily_banner_keeps_missing_metrics_empty():
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "kunlik",
        "columns": [{"name": "№", "type": "number"}, {"name": "Hudud", "type": "text"},
                    {"name": "Jami", "type": "number"}, {"name": "Invest", "type": "number"}],
        "rows": [
            {"№": "Toshkent viloyati", "Hudud": None, "Jami": 12, "Invest": 7},
            {"№": 1, "Hudud": "A", "Jami": 9, "Invest": 5},
            {"№": 2, "Hudud": "B", "Jami": 3, "Invest": 2},
        ],
    }
    raw = {"banners": [{
        "title": "Kunlik", "sheet": "kunlik", "total_row_column": "№",
        "total_row_value": "Toshkent viloyati", "fact_column": "Jami",
        "sectors": [{"label": "Investitsiya", "fact_column": "Invest"}],
        "region_column": "Hudud", "region_fact_column": "Jami", "region_limit": 10,
    }]}

    spec, rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert rejects == []
    banner = dash.compute(spec, parsed)["banners"][0]
    assert banner["totals"] == {"plan": None, "fact": 12.0, "percent": None, "difference": None}
    assert banner["rank_by"] == "fact"
    assert [row["name"] for row in banner["regions"]] == ["B", "A"]


def test_dashboard_banner_keeps_working_without_optional_sector_table():
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "S",
        "columns": [
            {"name": "№", "type": "number"},
            {"name": "Hudud", "type": "text"},
            {"name": "Jami", "type": "number"},
        ],
        "rows": [
            {"№": "Toshkent viloyati", "Hudud": None, "Jami": 10},
            {"№": 1, "Hudud": "A", "Jami": 10},
        ],
    }
    spec, rejects = dash.validate_spec({"banners": [{
        "title": "Davr", "sheet": "S", "total_row_column": "№",
        "total_row_value": "Toshkent viloyati", "fact_column": "Jami",
        "sectors": [], "region_column": "Hudud", "region_fact_column": "Jami",
    }]}, parsed, trusted=False)

    assert rejects == []
    assert len(spec["banners"]) == 1
    assert spec["banners"][0]["sectors"] == []
    computed = dash.compute(spec, parsed)["banners"][0]
    assert computed["values"]["fact"] == 10
    assert computed["sectors"] == []


def test_dashboard_banner_supports_ten_independent_formatted_columns():
    from app.domains.dashboard_files import dashboard as dash

    numeric_columns = [f"Qiymat {index}" for index in range(1, 11)]
    parsed = {
        "sheet_name": "S",
        "columns": [
            {"name": "Hudud", "type": "text"},
            *[{"name": name, "type": "number"} for name in numeric_columns],
        ],
        "rows": [{"Hudud": "Toshkent viloyati", **{
            name: index for index, name in enumerate(numeric_columns, 1)
        }}],
    }
    raw = {"banners": [{
        "title": "Davr", "sheet": "S",
        "total_row_column": "Hudud", "total_row_value": "Toshkent viloyati",
        "columns": [{
            "key": f"metric_{index}", "label": f"Ko'rsatkich {index}",
            "column": name, "unit": "%" if index == 1 else "ta",
            "decimal_places": index % 3, "value_format": "auto",
        } for index, name in enumerate(numeric_columns, 1)],
        "sectors": [],
    }]}

    spec, rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert rejects == []
    assert len(spec["banners"][0]["columns"]) == 10
    computed = dash.compute(spec, parsed)["banners"][0]
    assert computed["values"] == {
        f"metric_{index}": float(index) for index in range(1, 11)
    }
    assert computed["columns"][0]["unit"] == "%"
    assert computed["columns"][0]["decimal_places"] == 1


def test_banner_merges_excel_columns_from_multiple_sheets_and_manual_value():
    """Bitta Davr banneri bir necha varaq va qo'lda kiritilgan qiymatni
    bitta ko'rsatkichlar qatorida birlashtiradi."""
    from app.domains.dashboard_files import dashboard as dash
    from app.domains.dashboard_files.schemas import ReportDashboardSpec

    parsed = {"sheets": [
        {
            "sheet_name": "Yanvar",
            "columns": [
                {"name": "Hudud", "type": "text"},
                {"name": "Fakt", "type": "number"},
            ],
            "rows": [{"Hudud": "JAMI", "Fakt": 12}],
        },
        {
            "sheet_name": "Fevral",
            "columns": [
                {"name": "Nomi", "type": "text"},
                {"name": "Reja", "type": "number"},
            ],
            "rows": [{"Nomi": "Toshkent viloyati", "Reja": 20}],
        },
    ]}
    raw = {"banners": [{
        "title": "Ikki oy", "sheet": "Yanvar", "sheets": ["Yanvar", "Fevral"],
        "total_row_column": "Hudud", "total_row_value": "JAMI",
        "columns": [
            {
                "key": "yanvar", "label": "Yanvar amalda", "source": "excel",
                "sheet": "Yanvar", "row_column": "Hudud", "row_value": "JAMI",
                "column": "Fakt",
            },
            {
                "key": "fevral", "label": "Fevral reja", "source": "excel",
                "sheet": "Fevral", "row_column": "Nomi",
                "row_value": "Toshkent viloyati", "column": "Reja",
            },
            {
                "key": "izoh_raqami", "label": "Qo'lda", "source": "manual",
                "manual_value": 7.5, "unit": "ta",
            },
        ],
        "sectors": [],
    }]}

    spec, rejects = dash.validate_spec(raw, parsed, trusted=True)
    assert rejects == []
    ReportDashboardSpec.model_validate(spec)
    assert spec["banners"][0]["sheets"] == ["Yanvar", "Fevral"]
    banner = dash.compute(spec, parsed)["banners"][0]
    assert banner["values"] == {"yanvar": 12.0, "fevral": 20.0, "izoh_raqami": 7.5}

    untrusted, ai_rejects = dash.validate_spec(raw, parsed, trusted=False)
    assert any("qo'lda qiymati" in reason for reason in ai_rejects)
    assert all(
        column["key"] != "izoh_raqami"
        for column in untrusted["banners"][0]["columns"]
    )


def test_dashboard_openai_retries_empty_or_truncated_json(monkeypatch):
    from app.domains.dashboard_files import dashboard as dash

    replies = iter(["", '{"banners": [], "kpis": [], "tables": []}'])
    limits: list[int] = []

    def fake_complete(**kwargs):
        limits.append(kwargs["max_output_tokens"])
        return next(replies)

    monkeypatch.setattr(dash, "complete", fake_complete)

    assert dash._call_openai("system", "user")["banners"] == []
    assert limits == [12000, 16000]


def test_dashboard_openai_recovers_blocks_when_both_json_responses_are_truncated(
    monkeypatch,
):
    from app.domains.dashboard_files import dashboard as dash

    replies = iter([
        '{"banners":[],"kpis":[{"label":"Jami","column":"Reja",'
        '"aggregate":"sum"}],"tables":[',
        '{"notes":[{"title":"Izoh","text":"Tayyor"}],'
        '"tables":[{"title":"Kesilgan jadval",',
    ])
    limits: list[int] = []

    def fake_complete(**kwargs):
        limits.append(kwargs["max_output_tokens"])
        return next(replies)

    monkeypatch.setattr(dash, "complete", fake_complete)

    raw = dash._call_openai("system", "user")
    spec, _rejects = dash.validate_spec(raw, _simple_book(), trusted=False)

    assert spec["kpis"][0]["label"] == "Jami"
    assert spec["kpis"][0]["column"] == "Reja"
    assert spec["notes"][0]["text"] == "Tayyor"
    assert limits == [12000, 16000]


def test_banner_sheet_mentions_do_not_confuse_july_with_longer_names():
    from app.domains.dashboard_files import dashboard as dash

    sheets = [
        {"sheet_name": "июль"},
        {"sheet_name": "январь-июль"},
        {"sheet_name": "бир кунда  июль"},
    ]
    assert dash._mentioned_sheet_names("Davr: июль sheet bo'yicha", sheets) == ["июль"]
    assert dash._mentioned_sheet_names(
        "январь-июль, июль va бир кунда июль sheetlari", sheets
    ) == ["июль", "январь-июль", "бир кунда  июль"]


def test_parse_workbook_reads_sheets_after_the_twelfth_position():
    from io import BytesIO
    from openpyxl import Workbook
    from app.domains.data_reports.excel import parse_workbook

    workbook = Workbook()
    for index in range(13):
        sheet = workbook.active if index == 0 else workbook.create_sheet()
        sheet.title = f"Varaq {index + 1}"
        sheet.append(["Hudud", "Qiymat"])
        sheet.append(["A", index])
    payload = BytesIO()
    workbook.save(payload)

    parsed = parse_workbook(payload.getvalue())
    assert parsed["sheet_names"][-1] == "Varaq 13"


def test_dashboard_drops_blocks_whose_columns_are_not_in_the_sheet():
    """AI o'ylab topgan ustun dashboardga tushmaydi."""
    from app.domains.dashboard_files import dashboard as dash

    spec, rejects = dash.validate_spec(
        {
            "kpis": [
                {"label": "Yo'q", "column": "Bunday ustun yo'q", "aggregate": "sum"},
                {"label": "Bor", "column": "Reja", "aggregate": "sum"},
                # Matn ustuni ustidan yig'indi — mumkin emas (count'dan tashqari).
                {"label": "Matn", "column": "Hudud", "aggregate": "sum"},
            ],
            "highlights": [
                {
                    "title": "Yaroqsiz",
                    "category_column": "Hudud",
                    "value_column": "Yo'q ustun",
                    "direction": "best",
                }
            ],
        },
        _parsed_sheet(),
    )

    assert [k["column"] for k in spec["kpis"]] == ["Reja"]
    assert spec["highlights"] == []
    # Rad etish sabablari LLM'ga ikkinchi urinishda ko'rsatiladi.
    assert rejects


def test_dashboard_spec_resolves_column_names_that_drifted():
    """Excel sarlavhasi qator uzilishi bilan kelsa ham blok yo'qolmaydi."""
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "S",
        "row_count": 1,
        "columns": [{"name": "Reja (mln so'm)", "type": "number"}],
        "rows": [{"Reja (mln so'm)": 10}],
    }
    spec, _ = dash.validate_spec(
        {"kpis": [{"label": "Reja", "column": "Reja", "aggregate": "sum"}]}, parsed
    )
    assert spec["kpis"][0]["column"] == "Reja (mln so'm)"


def test_dashboard_ai_instruction_is_retained_in_the_main_prompt():
    """Tasdiqlangan AI tahriri keyingi fayl generatsiyasiga ham o'tadi."""
    from app.domains.dashboard_files import dashboard as dash

    prompt = dash.append_prompt_instruction("Faqat reja va faktni ko'rsat", "Tumanlar kesimida diagramma qo'sh")

    assert "Faqat reja va faktni ko'rsat" in prompt
    assert "Tumanlar kesimida diagramma qo'sh" in prompt
    assert dash.append_prompt_instruction(prompt, "Tumanlar kesimida diagramma qo'sh") == prompt


def test_dashboard_fallback_spec_needs_no_ai():
    from app.domains.dashboard_files import dashboard as dash

    spec = dash.fallback_spec(_parsed_sheet())
    assert not dash.is_empty(spec)
    out = dash.compute(spec, _parsed_sheet())
    # Standart dashboard = ko'rsatkich kartochkalari + mini jadval. Jadvalda
    # reja/fakt juftligi bor, shuning uchun reyting ro'yxati emas, foizli
    # mini jadval chiqadi — eng ko'p ishlatiladigan ko'rinish aynan shu.
    assert out["kpis"] and out["tables"]
    assert [t["direction"] for t in out["tables"]] == ["best", "worst"]
    assert out["highlights"] == []


def test_dashboard_skips_single_category_highlight():
    """Bitta toifa — taqqoslash emas, shuning uchun blok chiqarilmaydi."""
    from app.domains.dashboard_files import dashboard as dash

    parsed = {
        "sheet_name": "S",
        "row_count": 2,
        "columns": [{"name": "Hudud", "type": "text"}, {"name": "Reja", "type": "number"}],
        "rows": [{"Hudud": "Angren", "Reja": 1}, {"Hudud": "Angren", "Reja": 2}],
    }
    out = dash.compute(
        {
            "kpis": [],
            "highlights": [{
                "title": "Eng yuqori",
                "category_column": "Hudud",
                "value_column": "Reja",
                "aggregate": "sum",
                "direction": "best",
                "unit": "",
            }],
        },
        parsed,
    )
    assert out["highlights"] == []


# ── ko'p varaqli fayl va diagrammalar ────────────────────────────────────────


def _multi_sheet_bytes():
    """Uch varaqli fayl: ma'lumot, oylar, va sarlavhasiz «ko'rsatma» varag'i."""
    import io

    from openpyxl import Workbook

    wb = Workbook()
    s1 = wb.active
    s1.title = "Tumanlar"
    s1.append(["Tuman", "Reja", "Fakt"])
    for row in [("Chirchiq", 12000, 13400), ("Angren", 9000, 6100), ("Bekobod", 7000, 7050)]:
        s1.append(row)

    s2 = wb.create_sheet("Oylar")
    s2.append(["Oy", "Tushum"])
    for row in [("Yanvar", 340), ("Fevral", 390), ("Mart", 460)]:
        s2.append(row)

    s3 = wb.create_sheet("Ko'rsatma")
    s3.append(["Faqat bitta izoh"])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_parse_workbook_reads_every_sheet_and_skips_the_unreadable_one():
    """`parse_excel` faqat eng katta varaqni oladi — «2-varaqdan ol» degan
    ko'rsatma shuning uchun bajarilmasdi. `parse_workbook` hammasini o'qiydi."""
    from app.domains.data_reports.excel import parse_excel, parse_workbook

    book = parse_workbook(_multi_sheet_bytes())

    assert book["sheet_names"] == ["Tumanlar", "Oylar"]
    assert [s["sheet_name"] for s in book["skipped"]] == ["Ko'rsatma"]
    # Eski yo'l hamon bitta varaqni qaytaradi — o'zgarmagani tekshiriladi.
    assert parse_excel(_multi_sheet_bytes())["sheet_name"] == "Tumanlar"


def test_parse_excel_skips_a_larger_helper_sheet_without_a_table_header():
    """Bandlik.xlsx kabi: eng katta hisob-kitob varag'i yaroqsiz bo'lsa ham
    keyingi haqiqiy jadval tanlanadi."""
    import io
    from openpyxl import Workbook
    from app.domains.data_reports.excel import parse_excel

    workbook = Workbook()
    helper = workbook.active
    helper.title = "ishlash (report)"
    for row in range(30):
        helper.append([row * 20 + column for column in range(20)])

    report = workbook.create_sheet("yanvar-iyul")
    report.append(["Hudud", "Reja", "Amalda"])
    report.append(["Toshkent", 100, 115])
    payload = io.BytesIO()
    workbook.save(payload)

    parsed = parse_excel(payload.getvalue())
    assert parsed["sheet_name"] == "yanvar-iyul"
    assert parsed["rows"][0]["Hudud"] == "Toshkent"


def test_excel_parsers_ignore_hidden_and_very_hidden_sheets():
    import io
    from openpyxl import Workbook
    from app.domains.data_reports.excel import parse_excel, parse_workbook

    workbook = Workbook()
    visible = workbook.active
    visible.title = "Visible"
    visible.append(["Hudud", "Qiymat"])
    visible.append(["A", 10])
    for title, state in (("Hidden", "hidden"), ("Very hidden", "veryHidden")):
        sheet = workbook.create_sheet(title)
        sheet.sheet_state = state
        sheet.append(["Maxfiy", "Qiymat"])
        sheet.append(["X", 999])
    payload = io.BytesIO()
    workbook.save(payload)

    assert parse_excel(payload.getvalue())["sheet_name"] == "Visible"
    parsed = parse_workbook(payload.getvalue())
    assert parsed["sheet_names"] == ["Visible"]
    assert parsed["skipped"] == []


def test_dashboard_blocks_read_the_sheet_they_name():
    from app.domains.data_reports.excel import parse_workbook
    from app.domains.dashboard_files import dashboard as dash

    book = parse_workbook(_multi_sheet_bytes())
    spec, rejects = dash.validate_spec(
        {
            "kpis": [
                {"label": "Jami fakt", "sheet": "Tumanlar", "column": "Fakt", "aggregate": "sum"},
                {"label": "Jami tushum", "sheet": "Oylar", "column": "Tushum", "aggregate": "sum"},
            ]
        },
        book,
    )
    assert rejects == []

    out = dash.compute(spec, book)
    assert [(k["value"], k["sheet"]) for k in out["kpis"]] == [
        (13400 + 6100 + 7050, "Tumanlar"),
        (340 + 390 + 460, "Oylar"),
    ]


def test_dashboard_resolves_a_sheet_named_by_position():
    """Model «2-varaq» deb yozsa ham to'g'ri varaq topiladi."""
    from app.domains.data_reports.excel import parse_workbook
    from app.domains.dashboard_files import dashboard as dash

    book = parse_workbook(_multi_sheet_bytes())
    spec, _ = dash.validate_spec(
        {"kpis": [{"label": "Tushum", "sheet": "2-varaq", "column": "Tushum", "aggregate": "sum"}]},
        book,
    )
    assert spec["kpis"][0]["sheet"] == "Oylar"


def test_dashboard_builds_the_requested_chart():
    from app.domains.data_reports.excel import parse_workbook
    from app.domains.dashboard_files import dashboard as dash

    book = parse_workbook(_multi_sheet_bytes())
    spec, rejects = dash.validate_spec(
        {
            "charts": [{
                "title": "Oylik dinamika",
                "sheet": "Oylar",
                "type": "line",
                "x_column": "Oy",
                "y_columns": ["Tushum"],
                "aggregate": "sum",
            }]
        },
        book,
    )
    assert rejects == []

    chart = dash.compute(spec, book)["charts"][0]
    assert chart["type"] == "line"
    assert chart["series"] == ["Tushum"]
    # Jadvaldagi tartib saqlanadi — chiziqli diagramma sakramasligi kerak.
    assert [p["x"] for p in chart["data"]] == ["Yanvar", "Fevral", "Mart"]
    assert [p["Tushum"] for p in chart["data"]] == [340.0, 390.0, 460.0]


def test_dashboard_chart_drops_non_numeric_measures_and_caps_a_pie():
    from app.domains.data_reports.excel import parse_workbook
    from app.domains.dashboard_files import dashboard as dash

    book = parse_workbook(_multi_sheet_bytes())
    spec, rejects = dash.validate_spec(
        {
            "charts": [
                # Matn ustuni o'lchov bo'la olmaydi → butun blok tushadi.
                {"title": "Yaroqsiz", "sheet": "Tumanlar", "type": "bar",
                 "x_column": "Tuman", "y_columns": ["Tuman"], "aggregate": "sum"},
                # Doiraviy diagramma bitta o'lchovni ko'rsatadi.
                {"title": "Ulush", "sheet": "Tumanlar", "type": "pie",
                 "x_column": "Tuman", "y_columns": ["Reja", "Fakt"], "aggregate": "sum"},
            ]
        },
        book,
    )
    assert [c["title"] for c in spec["charts"]] == ["Ulush"]
    assert spec["charts"][0]["y_columns"] == ["Reja"]
    assert rejects


def test_dashboard_fallback_spec_has_numbers_but_no_chart():
    """Zaxira ta'rif diagramma QO'SHMAYDI: so'ralmagan diagramma dashboardni
    to'ldirib tashlaydi. Kerak bo'lsa tahrirlagichdan qo'shiladi."""
    from app.domains.data_reports.excel import parse_workbook
    from app.domains.dashboard_files import dashboard as dash

    book = parse_workbook(_multi_sheet_bytes())
    spec = dash.fallback_spec(book)
    out = dash.compute(spec, book)

    assert out["kpis"] and out["tables"]
    assert out["charts"] == []
    assert out["sheet_names"] == ["Tumanlar", "Oylar"]


# ── admin tahrirlaydigan elementlar ──────────────────────────────────────────


def _simple_book():
    from app.domains.data_reports.excel import parse_workbook

    return parse_workbook(_multi_sheet_bytes())


def test_mini_table_optional_drilldown_links_only_related_excel_rows():
    """Ko'rinadigan ota nomi tahrirlangan bo'lsa ham bog'lanish Excelning asl
    qiymati bilan qoladi; boshqa tumanning sohalari aralashmasligi kerak."""
    import io

    from openpyxl import Workbook

    from app.domains.dashboard_files import dashboard as dash
    from app.domains.data_reports.excel import parse_workbook

    wb = Workbook()
    parent = wb.active
    parent.title = "Hududlar"
    parent.append(["Hudud", "Reja", "Fakt"])
    parent.append(["Bekobod", 100, 80])
    parent.append(["Angren", 70, 65])
    children = wb.create_sheet("Sohalar")
    children.append(["Hudud", "Soha", "Reja", "Fakt"])
    children.append(["Bekobod", "Sanoat", 60, 45])
    children.append(["Bekobod", "Qurilish", 40, 35])
    children.append(["Angren", "Sanoat", 70, 65])
    payload = io.BytesIO()
    wb.save(payload)
    book = parse_workbook(payload.getvalue())

    spec, rejects = dash.validate_spec({"tables": [{
        "title": "Hududlar",
        "sheet": "Hududlar",
        "columns": [{"column": "Hudud"}, {"column": "Fakt"}],
        "row_labels": {"Bekobod": "Bekobod tumani"},
        "aggregate": "sum",
        "direction": "worst",
        "limit": 10,
        "drilldown": {
            "title": "Sohalar kesimida",
            "sheet": "Sohalar",
            "parent_column": "Hudud",
            "columns": [
                {"column": "Soha"},
                {"column": "Reja"},
                {"column": "Fakt"},
                {"column": "__difference__", "calculation": "difference",
                 "plan_column": "Reja", "fact_column": "Fakt", "label": "Farq"},
            ],
            "aggregate": "sum",
            "direction": "best",
            "limit": 20,
        },
    }]}, book, trusted=False)

    assert rejects == []
    table = dash.compute(spec, book)["tables"][0]
    assert table["drilldown"]["title"] == "Sohalar kesimida"
    bekobod = next(row for row in table["rows"] if row["name"] == "Bekobod tumani")
    angren = next(row for row in table["rows"] if row["name"] == "Angren")
    assert [row["name"] for row in bekobod["children"]] == ["Sanoat", "Qurilish"]
    assert bekobod["children"][0]["values"]["__difference__"] == -15
    assert [row["name"] for row in angren["children"]] == ["Sanoat"]


def test_mini_table_without_drilldown_keeps_plain_rows():
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    spec, _ = dash.validate_spec({"tables": [{
        "title": "Oddiy",
        "sheet": "Tumanlar",
        "columns": [{"column": "Tuman"}, {"column": "Fakt"}],
        "aggregate": "sum",
        "direction": "best",
        "limit": 5,
    }]}, book)
    table = dash.compute(spec, book)["tables"][0]
    assert table["drilldown"] is None
    assert all("children" not in row for row in table["rows"])


def test_mini_table_column_group_drilldown_reads_children_from_same_parent_row():
    """Bitta hudud qatoridagi ko'p pog'onali soha ustunlari ochilganda har
    biri alohida bola qatoriga aylanadi; JAMI ustunlari ota jadvalda qoladi."""
    from app.domains.dashboard_files import dashboard as dash

    book = {"sheets": [{
        "sheet_name": "Iyul",
        "row_count": 2,
        "columns": [
            {"name": "Hudud", "type": "text"},
            {"name": "JAMI · reja", "type": "number"},
            {"name": "JAMI · amalda", "type": "number"},
            {"name": "Investitsiya loyihalari · reja", "type": "number"},
            {"name": "Investitsiya loyihalari · amalda", "type": "number"},
            {"name": "Investitsiya loyihalari · foizda", "type": "number", "percent_format": True},
            {"name": "Xizmat ko'rsatish · reja", "type": "number"},
            {"name": "Xizmat ko'rsatish · amalda", "type": "number"},
            {"name": "Xizmat ko'rsatish · foizda", "type": "number", "percent_format": True},
        ],
        "rows": [
            {"Hudud": "Nurafshon", "JAMI · reja": 153, "JAMI · amalda": 401,
             "Investitsiya loyihalari · reja": 13, "Investitsiya loyihalari · amalda": 1,
             "Investitsiya loyihalari · foizda": 0.077,
             "Xizmat ko'rsatish · reja": 17, "Xizmat ko'rsatish · amalda": 75,
             "Xizmat ko'rsatish · foizda": 4.41},
            {"Hudud": "Bekobod", "JAMI · reja": 298, "JAMI · amalda": 315,
             "Investitsiya loyihalari · reja": 34, "Investitsiya loyihalari · amalda": 23,
             "Investitsiya loyihalari · foizda": 0.676,
             "Xizmat ko'rsatish · reja": 52, "Xizmat ko'rsatish · amalda": 56,
             "Xizmat ko'rsatish · foizda": 1.077},
        ],
    }]}
    raw = {"tables": [{
        "title": "Hududlar",
        "sheet": "Iyul",
        "columns": [{"column": "Hudud"}, {"column": "JAMI · reja"}, {"column": "JAMI · amalda"}],
        "aggregate": "sum", "direction": "best", "limit": 10,
        "drilldown": {
            "title": "Sohalar kesimida", "mode": "column_groups",
            "sheet": "Iyul", "parent_column": "Hudud", "aggregate": "first",
            "groups": [
                {"label": "Investitsiya loyihalari", "columns": [
                    {"column": "Investitsiya loyihalari · reja", "label": "Reja"},
                    {"column": "Investitsiya loyihalari · amalda", "label": "Amalda"},
                    {"column": "Investitsiya loyihalari · foizda", "label": "Foizda", "unit": "%"},
                ]},
                {"label": "Xizmat ko'rsatish", "columns": [
                    {"column": "Xizmat ko'rsatish · reja", "label": "Reja"},
                    {"column": "Xizmat ko'rsatish · amalda", "label": "Amalda"},
                    {"column": "Xizmat ko'rsatish · foizda", "label": "Foizda", "unit": "%"},
                ]},
            ],
        },
    }]}

    spec, rejects = dash.validate_spec(raw, book, trusted=False)
    assert rejects == []
    table = dash.compute(spec, book)["tables"][0]
    nurafshon = next(row for row in table["rows"] if row["name"] == "Nurafshon")
    bekobod = next(row for row in table["rows"] if row["name"] == "Bekobod")
    assert [child["name"] for child in nurafshon["children"]] == [
        "Investitsiya loyihalari", "Xizmat ko'rsatish",
    ]
    assert list(nurafshon["children"][0]["values"].values()) == [13, 1, 0.077]
    assert nurafshon["children"][0]["formats"]["__group_value_2"]["percent_mode"] == "fraction"
    assert list(bekobod["children"][0]["values"].values()) == [34, 23, 0.676]
    assert [column["label"] for column in table["drilldown"]["columns"]] == [
        "Nomi", "Reja", "Amalda", "Foizda",
    ]


def test_column_group_drilldown_safely_normalizes_bad_limit_and_count_difference():
    from app.domains.dashboard_files import dashboard as dash

    book = {"sheets": [{
        "sheet_name": "S",
        "row_count": 1,
        "columns": [
            {"name": "Hudud", "type": "text"},
            {"name": "Jami", "type": "number"},
            {"name": "Soha · reja", "type": "number"},
            {"name": "Soha · amalda", "type": "number"},
        ],
        "rows": [{"Hudud": "A", "Jami": 5, "Soha · reja": 2, "Soha · amalda": 5}],
    }]}
    spec, _ = dash.validate_spec({"tables": [{
        "title": "T", "sheet": "S",
        "columns": [{"column": "Hudud"}, {"column": "Jami"}],
        "aggregate": "sum", "direction": "best", "limit": 5,
        "drilldown": {
            "title": "D", "mode": "column_groups", "sheet": "S",
            "parent_column": "Hudud", "aggregate": "count", "limit": "abc",
            "groups": [{"label": "Soha", "columns": [{
                "column": "__difference__", "calculation": "difference",
                "plan_column": "Soha · reja", "fact_column": "Soha · amalda",
                "label": "Farq",
            }]}],
        },
    }]}, book, trusted=False)

    drill = spec["tables"][0]["drilldown"]
    assert drill["limit"] == 20
    assert drill["aggregate"] == "sum"
    child = dash.compute(spec, book)["tables"][0]["rows"][0]["children"][0]
    assert child["values"]["__group_value_0"] == 3


def test_contradictory_rows_drilldown_auto_switches_to_grouped_headers():
    """LLM ota va bola nomiga bir xil hudud ustunini tanlasa, hudud o'ziga
    child bo'lmasin; non-JAMI grouped headerlar avtomatik childga aylansin."""
    from app.domains.dashboard_files import dashboard as dash

    book = {"sheets": [{
        "sheet_name": "Iyul", "row_count": 1,
        "columns": [
            {"name": "Hududlar nomi", "type": "text"},
            {"name": "JAMI · reja", "type": "number"},
            {"name": "Investitsiya · reja", "type": "number"},
            {"name": "Investitsiya · amalda", "type": "number"},
            {"name": "Investitsiya · foizda", "type": "number", "percent_format": True},
            {"name": "Manzil · nomi", "type": "text"},
        ],
        "rows": [{"Hududlar nomi": "Nurafshon", "JAMI · reja": 153,
                  "Investitsiya · reja": 13, "Investitsiya · amalda": 1,
                  "Investitsiya · foizda": 0.077, "Manzil · nomi": "Markaz"}],
    }]}
    raw = {"tables": [{
        "title": "Hududlar", "sheet": "Iyul",
        "columns": [{"column": "Hududlar nomi"}, {"column": "JAMI · reja"}],
        "aggregate": "sum", "direction": "best", "limit": 10,
        "drilldown": {
            "title": "Tafsilotlar", "mode": "rows", "sheet": "Iyul",
            "parent_column": "Hududlar nomi",
            "columns": [{"column": "Hududlar nomi"}, {"column": "JAMI · reja"}],
            "aggregate": "sum", "direction": "best", "limit": 20,
        },
    }]}

    spec, rejects = dash.validate_spec(raw, book, trusted=False)
    assert rejects == []
    assert spec["tables"][0]["drilldown"]["mode"] == "column_groups"
    children = dash.compute(spec, book)["tables"][0]["rows"][0]["children"]
    assert [child["name"] for child in children] == ["Investitsiya"]
    assert list(children[0]["values"].values()) == [13, 1, 0.077]


def test_manual_kpi_keeps_the_admin_value_and_needs_no_column():
    """Jadvalda yo'q ko'rsatkich (masalan yillik reja) — qiymatni admin
    kiritadi. Bu «raqam har doim jadvaldan» qoidasini buzmaydi: qiymatni
    odam kiritgan, AI emas."""
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    spec, rejects = dash.validate_spec(
        {"kpis": [
            {"label": "Yillik reja", "source": "manual", "manual_value": 60000, "unit": "mln"},
            {"label": "Qiymatsiz", "source": "manual"},
        ]},
        book,
    )

    assert [k["label"] for k in spec["kpis"]] == ["Yillik reja"]
    assert rejects  # qiymatsiz blok sababi bilan tushib qoladi

    kpi = dash.compute(spec, book)["kpis"][0]
    assert kpi["value"] == 60000
    assert kpi["source"] == "manual"


def _percent_book():
    """Foiz ustuni TAYYOR yozilgan fayl — hokimlik jadvallarining odatiy holi.

    «Ijro foizi» ataylab `fakt/reja*100` ga teng EMAS (boshqa maxraj bilan
    hisoblangan), shunda foiz fayldan olinganini test aniq ko'rsatadi."""
    import io

    from openpyxl import Workbook

    from app.domains.data_reports.excel import parse_workbook

    wb = Workbook()
    s = wb.active
    s.title = "Tumanlar"
    s.append(["Tuman", "Reja", "Fakt", "Ijro foizi"])
    for row in [("Chirchiq", 100, 50, 88.0), ("Angren", 200, 50, 71.0), ("Bekobod", 0, 40, 64.0)]:
        s.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return parse_workbook(buf.getvalue())


def test_percent_is_just_another_column_from_the_file():
    """Foiz — ajratilgan maydon emas, oddiy Excel ustuni: u ham `columns` ga
    yoziladi va hech qachon hisoblanmaydi."""
    from app.domains.dashboard_files import dashboard as dash

    book = _percent_book()
    spec, _ = dash.validate_spec(
        {"tables": [{
            "title": "Ijro", "sheet": "Tumanlar", "limit": 20,
            "columns": ["Tuman", "Reja", "Fakt", "Ijro foizi"],
            "sort_by": "Ijro foizi", "direction": "best",
        }]},
        book,
    )
    rows = dash.compute(spec, book)["tables"][0]["rows"]
    # Fayldagi foiz `Fakt/Reja*100` ga teng emas — aynan fayldagisi chiqadi.
    assert [(r["name"], r["values"]["Ijro foizi"]) for r in rows] == [
        ("Chirchiq", 88.0),
        ("Angren", 71.0),
        ("Bekobod", 64.0),
    ]
    # Rejasi nol qator ham jadvalda: hech narsa nolga bo'linmaydi.
    assert rows[-1]["values"]["Reja"] == 0.0


def test_mini_table_keeps_a_single_excel_row():
    """Bitta ma'lumot qatori ham mini-jadval sifatida yo'qolib ketmaydi."""
    from app.domains.dashboard_files import dashboard as dash

    book = _percent_book()
    sheet = book["sheets"][0]
    sheet["rows"] = sheet["rows"][:1]
    sheet["row_count"] = 1

    spec, rejects = dash.validate_spec(
        {"tables": [{
            "title": "Yagona qator", "sheet": "Tumanlar", "limit": 1,
            "columns": ["Tuman", "Reja", "Fakt"],
        }]},
        book,
    )

    assert not rejects
    table = dash.compute(spec, book)["tables"][0]
    assert [(row["name"], row["values"]["Fakt"]) for row in table["rows"]] == [("Chirchiq", 50.0)]


def test_ai_spec_may_not_invent_numbers_the_file_does_not_have():
    """`trusted=False` — LLM yozgan ta'rifda raqam O'ZI yoziladigan maydon
    (qo'lda KPI) tushadi. Mini jadvalda bunday maydon umuman yo'q: uning
    har bir katagi Excel ustunidan keladi."""
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    raw = {
        "kpis": [
            {"label": "O'ylab topilgan", "source": "manual", "manual_value": 999},
            {"label": "Haqiqiy", "sheet": "Tumanlar", "column": "Fakt", "aggregate": "sum"},
        ],
        "tables": [{
            "title": "T", "sheet": "Tumanlar", "limit": 20,
            "columns": ["Tuman", "Reja", "Fakt"],
            # Model o'ylab topgan qator — faqat odam qo'sha oladi.
            "extra_rows": [{"name": "Yo'q hudud", "values": {"Fakt": 250}}],
        }],
    }

    spec, rejects = dash.validate_spec(raw, book, trusted=False)

    assert [k["label"] for k in spec["kpis"]] == ["Haqiqiy"]
    assert spec["tables"][0]["extra_rows"] == []
    assert rejects

    names = [r["name"] for r in dash.compute(spec, book)["tables"][0]["rows"]]
    assert "Yo'q hudud" not in names

    # Tahrirlagichdan kelgan ta'rifda esa qo'lda KPI joyida qoladi.
    trusted_spec, _ = dash.validate_spec(raw, book)
    assert [k["label"] for k in trusted_spec["kpis"]] == ["O'ylab topilgan", "Haqiqiy"]


def test_highlight_row_count_is_editable_and_bounded():
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    base = {
        "title": "Reyting",
        "sheet": "Tumanlar",
        "category_column": "Tuman",
        "value_column": "Fakt",
        "direction": "best",
    }
    spec, _ = dash.validate_spec(
        {"highlights": [
            {**base, "limit": 2},
            {**base, "title": "Juda katta", "limit": 999},
            {**base, "title": "Juda kichik", "limit": 1},
            # 0 / bo'sh — «ko'rsatilmagan» degani, standart qiymat olinadi.
            {**base, "title": "Ko'rsatilmagan", "limit": 0},
        ]},
        book,
    )

    assert [h["limit"] for h in spec["highlights"]] == [
        2,
        dash.HIGHLIGHT_ROWS_CEILING,
        dash.MIN_HIGHLIGHT_ROWS,
        dash.MAX_HIGHLIGHT_ROWS,
    ]
    # Jadvalda 3 ta tuman bor — limit=2 bo'lganda ikkitasi ko'rinadi.
    assert len(dash.compute(spec, book)["highlights"][0]["items"]) == 2


def _three_level_header_bytes():
    """Uch pog'onali sarlavha: guruh → reja/fakt → o'lchov birligi."""
    import io

    from openpyxl import Workbook

    wb = Workbook()
    sheet = wb.active
    sheet.title = "Hududlar kesimida"
    sheet.append(["Hudud", "Sanoat", None, None, None, "Qishloq", None])
    sheet.append([None, "Reja", None, "Fakt", None, "Reja", "Fakt"])
    sheet.append([None, "mlrd", "%", "mlrd", "%", None, None])
    sheet.append(["Chirchiq", 10, 5, 12, 6, 7, 8])
    sheet.append(["Angren", 20, 5, 15, 4, 9, 10])

    other = wb.create_sheet("Oylar")
    other.append(["Oy", "Reja", "Fakt"])
    other.append(["Yanvar", 1, 2])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_three_level_header_names_every_column():
    """Uch pog'onali sarlavhada har bir ustun o'z to'liq nomini oladi.

    Ilgari faqat bitta qo'shimcha pog'ona o'qilardi: uchinchisi birinchi
    MA'LUMOT qatori bo'lib qolardi va ustunlar bir-biridan farq qilmasdi.
    """
    from app.domains.data_reports.excel import parse_workbook

    book = parse_workbook(_three_level_header_bytes())
    sheet = next(s for s in book["sheets"] if s["sheet_name"] == "Hududlar kesimida")
    names = [c["name"] for c in sheet["columns"]]

    assert names == [
        "Hudud",
        "Sanoat · Reja · mlrd",
        "Sanoat · Reja · %",
        "Sanoat · Fakt · mlrd",
        "Sanoat · Fakt · %",
        # «%» qo'shni guruhga O'TMAYDI: yangi ota-nom birlashtirish
        # chegarasini bildiradi.
        "Qishloq · Reja",
        "Qishloq · Fakt",
    ]
    # Sarlavha qatorlari ma'lumotga tushib qolmagan.
    assert sheet["row_count"] == 2
    assert sheet["rows"][0]["Hudud"] == "Chirchiq"


def test_named_sheet_is_used_and_a_wrong_name_drops_the_block():
    """«Falon varaqdan ol» — jimgina boshqa varaqqa tushib ketmasin.

    Ilgari topilmagan varaq nomi asosiy varaqqa tushardi: dashboard to'lgan
    bo'lardi, lekin raqamlar BOSHQA varaqdan — xato ko'rinmasdi.
    """
    from app.domains.dashboard_files import dashboard as dash

    from app.domains.data_reports.excel import parse_workbook

    book = parse_workbook(_three_level_header_bytes())

    spec, _ = dash.validate_spec(
        {"kpis": [{"label": "Oylik reja", "sheet": "Oylar",
                   "column": "Reja", "aggregate": "sum"}]},
        book,
    )
    assert spec["kpis"][0]["sheet"] == "Oylar"

    spec, rejects = dash.validate_spec(
        {"kpis": [{"label": "Yo'q", "sheet": "Mavjud emas varaq",
                   "column": "Reja", "aggregate": "sum"}]},
        book,
    )
    assert spec["kpis"] == []
    assert any("Mavjud emas varaq" in r for r in rejects)


def test_skipped_sheets_are_reported_not_swallowed():
    from app.domains.dashboard_files import dashboard as dash

    book = {"sheets": [], "skipped": [
        {"sheet_name": "Hududlar", "reason": "Jadval sarlavhasi topilmadi"},
    ]}
    note = dash.skipped_note(book)
    assert "Hududlar" in note and "sarlavhasi topilmadi" in note
    # O'qilmagan varaq bo'lmasa promtga hech narsa qo'shilmaydi.
    assert dash.skipped_note({"sheets": [], "skipped": []}) == ""


def test_merge_specs_never_drops_an_existing_block():
    """«Element qo'sh» so'rovi hech qachon o'chirishga aylanmasligi kerak."""
    from app.domains.dashboard_files import dashboard as dash

    base = {
        "kpis": [{"label": "A", "column": "X", "source": "column"},
                 {"label": "B", "column": "Y", "source": "column"}],
        "charts": [{"title": "C1", "type": "bar", "x_column": "X", "y_columns": ["Y"]}],
        "highlights": [], "notes": [], "tables": [],
    }
    added = {
        # Takror — ikkinchi marta qo'shilmaydi.
        "kpis": [{"label": "B", "column": "Y", "source": "column"}],
        "tables": [{"title": "T", "category_column": "X", "plan_column": "Y",
                    "fact_column": "Z", "direction": "best"}],
        "charts": [], "highlights": [], "notes": [],
    }

    merged = dash.merge_specs(base, added)
    assert [k["label"] for k in merged["kpis"]] == ["A", "B"]
    assert [c["title"] for c in merged["charts"]] == ["C1"]
    assert [t["title"] for t in merged["tables"]] == ["T"]


def test_dashboard_keeps_more_than_four_mini_tables():
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    raw = {
        "tables": [
            {"title": f"Jadval {i}", "sheet": "Tumanlar", "columns": ["Tuman", "Reja"]}
            for i in range(5)
        ]
    }

    spec, rejects = dash.validate_spec(raw, book)

    assert not rejects
    assert len(spec["tables"]) == 5


def test_mini_table_sorts_by_a_chosen_column_or_keeps_sheet_order():
    """Tartiblash — `columns` dagi RAQAMLI ustunlardan biri bo'yicha. Boshqa
    nom (yoki eski «percent» kabi qiymat) berilsa jadvaldagi tartib qoladi."""
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    base = {
        "title": "T", "sheet": "Tumanlar", "direction": "best", "limit": 20,
        "columns": ["Tuman", "Reja", "Fakt"],
    }

    spec, _ = dash.validate_spec({"tables": [{**base, "sort_by": "Fakt"}]}, book)
    assert spec["tables"][0]["sort_by"] == "Fakt"
    assert [c["column"] for c in spec["tables"][0]["columns"]] == ["Tuman", "Reja", "Fakt"]
    rows = dash.compute(spec, book)["tables"][0]["rows"]
    assert [r["name"] for r in rows] == ["Chirchiq", "Bekobod", "Angren"]

    # `worst` — teskarisiga.
    spec, _ = dash.validate_spec(
        {"tables": [{**base, "sort_by": "Fakt", "direction": "worst"}]}, book
    )
    rows = dash.compute(spec, book)["tables"][0]["rows"]
    assert [r["name"] for r in rows] == ["Angren", "Bekobod", "Chirchiq"]

    for direction, expected in (
        ("ascending_green", ["Angren", "Bekobod", "Chirchiq"]),
        ("descending_red", ["Chirchiq", "Bekobod", "Angren"]),
    ):
        spec, _ = dash.validate_spec(
            {"tables": [{**base, "sort_by": "Fakt", "direction": direction}]},
            book,
        )
        assert spec["tables"][0]["direction"] == direction
        rows = dash.compute(spec, book)["tables"][0]["rows"]
        assert [r["name"] for r in rows] == expected

    # Ro'yxatda yo'q ustun (yoki eski "percent") — jadvaldagi tartib.
    for mode in ("percent", "Yo'q ustun", ""):
        spec, _ = dash.validate_spec({"tables": [{**base, "sort_by": mode}]}, book)
        assert spec["tables"][0]["sort_by"] == ""
        rows = dash.compute(spec, book)["tables"][0]["rows"]
        assert [r["name"] for r in rows] == ["Chirchiq", "Angren", "Bekobod"]


def test_ai_prompt_exposes_every_mini_table_order_and_color_combination():
    """AI `kattadan kichikka (qizil)`ni eski `worst`ga aylantirmasin."""
    from app.domains.dashboard_files import dashboard as dash

    assert "`worst` — kichikdan kattaga, qizil" in dash._SYSTEM
    assert "`ascending_green` — kichikdan" in dash._SYSTEM
    assert "`descending_red` — kattadan kichikka, qizil" in dash._SYSTEM


def test_mini_table_is_a_plain_column_list_and_computes_nothing():
    """Jadvalning har bir katagi — Excel katagi; ustunlar oddiy ro'yxat."""
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    spec, rejects = dash.validate_spec(
        {"tables": [{
            "title": "T", "sheet": "Tumanlar", "limit": 20,
            # Mavjud bo'lmagan ustun jimgina tushadi, blok yo'qolmaydi.
            "columns": [
                "Tuman",
                {"column": "Reja", "label": "Prognoz", "unit": "mlrd.so'm"},
                {"column": "Fakt", "unit": "%"},
                "Yo'q ustun",
            ],
        }]},
        book,
    )
    table = spec["tables"][0]
    assert [c["column"] for c in table["columns"]] == ["Tuman", "Reja", "Fakt"]
    # Sarlavha berilmasa ustunning O'Z nomi ishlatiladi.
    assert [c["label"] for c in table["columns"]] == ["Tuman", "Prognoz", "Fakt"]
    # Har bir ustun o'z birlik qiymatini saqlaydi; nomlar ustunida u bo'sh.
    assert [c["unit"] for c in table["columns"]] == ["", "mlrd.so'm", "%"]
    assert rejects  # topilmagan ustun sababi bilan aytiladi

    out = dash.compute(spec, book)["tables"][0]
    assert out["columns"][0]["numeric"] is False
    assert out["columns"][1]["numeric"] is True
    assert [c["unit"] for c in out["columns"]] == ["", "mlrd.so'm", "%"]
    # Qiymatlar AYNAN fayldagi kataklar — hech narsa hisoblanmagan.
    assert out["rows"][0] == {
        "name": "Chirchiq",
        "values": {"Reja": 12000.0, "Fakt": 13400.0},
    }

    # Qatorni chiqarib tashlash (katta-kichik harfga bardoshli).
    spec["tables"][0]["exclude_rows"] = ["chirCHIQ"]
    names = [r["name"] for r in dash.compute(spec, book)["tables"][0]["rows"]]
    assert names == ["Angren", "Bekobod"]

    # Nomlar ustunidan boshqa hech narsa qolmasa — blok o'tmaydi.
    spec2, rejects2 = dash.validate_spec(
        {"tables": [{"title": "T", "sheet": "Tumanlar", "columns": ["Tuman"]}]}, book
    )
    assert spec2["tables"] == [] and rejects2


def test_mini_table_rows_can_be_renamed_removed_and_added_by_hand():
    """Qator ustida uch amal: chiqarib tashlash, nomini o'zgartirish va
    qo'lda qo'shish. Birinchi ikkitasi qiymatlarga TEGMAYDI — fayldagi
    katak o'z joyida qoladi; uchinchisi esa faqat ODAM uchun."""
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    raw = {"tables": [{
        "title": "T", "sheet": "Tumanlar", "limit": 20,
        "columns": ["Tuman", "Reja", "Fakt"],
        "sort_by": "Fakt", "direction": "best",
        "exclude_rows": ["bekoBOD"],
        "row_labels": {"Chirchiq": "Chirchiq shahri"},
        "extra_rows": [{"name": "Qo'lda", "values": {"Reja": 1, "Fakt": 99999}}],
    }]}
    spec, _ = dash.validate_spec(raw, book)
    rows = dash.compute(spec, book)["tables"][0]["rows"]

    # Qo'lda qator fayldagilar bilan BIRGA tartiblanadi (99999 — eng katta).
    assert [r["name"] for r in rows] == ["Qo'lda", "Chirchiq shahri", "Angren"]
    # Nomi o'zgargan qatorning qiymatlari fayldagicha qoladi.
    chirchiq = rows[1]
    assert chirchiq["values"] == {"Reja": 12000.0, "Fakt": 13400.0}
    assert rows[0]["manual"] is True and chirchiq.get("manual") is None

    # AI yozgan ta'rifda qo'lda qator saqlanmaydi (nom o'zgartirish esa
    # raqam emas — u qolaveradi).
    ai_spec, rejects = dash.validate_spec(raw, book, trusted=False)
    assert ai_spec["tables"][0]["extra_rows"] == []
    assert ai_spec["tables"][0]["row_labels"] == {"Chirchiq": "Chirchiq shahri"}
    assert rejects


def test_mini_table_reads_a_legacy_saved_spec():
    """Saqlangan eski ta'rif (category/plan/fact/percent) yangi `columns` ga
    o'giriladi — DB'dagi dashboardlar tahrirlanmasdan ishlayveradi."""
    from app.domains.dashboard_files import dashboard as dash
    from app.domains.dashboard_files.schemas import ReportDashboardSpec

    book = _simple_book()
    spec, _ = dash.validate_spec(
        {"tables": [{
            "title": "Eski", "sheet": "Tumanlar",
            "category_column": "Tuman", "plan_column": "Reja",
            "fact_column": "Fakt", "plan_label": "Prognoz",
            "unit": "mln.so'm",
            # Yashirilgan ustun ko'chirilmaydi — u ko'rinmasligi kerak edi.
            "hidden_columns": ["fact"],
        }]},
        book,
    )
    table = spec["tables"][0]
    assert [c["column"] for c in table["columns"]] == ["Tuman", "Reja"]
    assert table["columns"][1]["label"] == "Prognoz"
    assert [c["unit"] for c in table["columns"]] == ["", "mln.so'm"]
    assert "unit" not in table
    assert "plan_column" not in table

    # API eski, allaqachon `columns` shaklida saqlangan JSONni to'g'ridan-to'g'ri
    # qaytarganda ham umumiy birlik qiymat ustunlariga ko'chadi.
    saved = ReportDashboardSpec.model_validate(
        {"tables": [{
            "title": "Eski columns",
            "unit": "mln.so'm",
            "columns": [
                {"column": "Tuman"},
                {"column": "Reja"},
                {"column": "Fakt"},
            ],
        }]}
    ).model_dump()
    saved_table = saved["tables"][0]
    assert [c["unit"] for c in saved_table["columns"]] == [
        "",
        "mln.so'm",
        "mln.so'm",
    ]
    assert saved_table["unit"] == ""


def test_notes_pass_through_untouched_and_drop_empty_text():
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    spec, _ = dash.validate_spec(
        {"notes": [
            {"title": "Manba", "text": "Moliya bo'limi", "tone": "info"},
            {"title": "Bo'sh", "text": "   "},
        ]},
        book,
    )

    assert spec["notes"] == [
        {"title": "Manba", "text": "Moliya bo'limi", "tone": "info"}
    ]
    # Izoh hisoblanmaydi — matni o'zgarishsiz o'tadi. Qo'shimcha `index`
    # tahrirlagich uchun: o'chirilgan blokni ko'rinishdan darhol topib olish
    # kerak, aks holda forma o'chib, dashboarddagi blok qolib ketardi.
    computed = dash.compute(spec, book)["notes"]
    assert [{k: v for k, v in n.items() if k != "index"} for n in computed] == spec["notes"]
    assert [n["index"] for n in computed] == [0]


def test_a_spec_with_only_notes_is_not_empty():
    """Faqat izohdan iborat ta'rif ham saqlanadi — aks holda admin yozgan matn
    «bo'sh ta'rif» deb tashlab yuborilardi."""
    from app.domains.dashboard_files import dashboard as dash

    assert dash.is_empty({"kpis": [], "highlights": [], "charts": [], "notes": []})
    assert not dash.is_empty(
        {"kpis": [], "highlights": [], "charts": [], "notes": [{"text": "x"}]}
    )


# ── xodimning qo'shimcha ko'rsatmasi va ta'rifning barqarorligi ──────────────


async def test_saved_spec_is_reused_without_calling_the_ai(monkeypatch):
    """Xodim promt bermay fayl yuklasa — dashboard TARKIBI o'zgarmaydi.

    Bu shu moduldagi eng muhim kafolat: admin bir marta sozlab qo'ygan
    ko'rinish har davrda bir xil bo'lishi kerak, faqat raqamlar yangilanadi.
    """
    from app.domains.dashboard_files import dashboard as dash

    async def _boom(**_kwargs):  # AI chaqirilsa test yiqiladi
        raise AssertionError("saqlangan ta'rif bo'lsa AI chaqirilmasligi kerak")

    monkeypatch.setattr(dash, "generate_spec", _boom)

    book = _simple_book()
    saved = {
        "kpis": [{
            "label": "Jami fakt", "sheet": "Tumanlar", "column": "Fakt",
            "aggregate": "sum", "unit": "", "tone": "primary",
        }],
        "highlights": [], "charts": [], "notes": [],
    }

    spec, dashboard, error, generated = await dash.build(
        title="T", admin_prompt="p", parsed=book, spec=saved
    )

    assert generated is False
    assert error is None
    assert [k["label"] for k in spec["kpis"]] == ["Jami fakt"]
    assert dashboard["kpis"][0]["value"] == 13400 + 6100 + 7050


async def test_slow_ai_returns_fallback_before_preview_client_times_out(monkeypatch):
    """AI retry osilib qolsa ham endpointga yaroqli dashboard tez qaytadi."""
    import time

    from app.domains.dashboard_files import dashboard as dash

    def _slow_call(_system, _user_msg):
        time.sleep(0.15)
        return {}

    monkeypatch.setattr(dash, "_SPEC_GENERATION_BUDGET_SECONDS", 0.02)
    monkeypatch.setattr(dash, "_call_openai", _slow_call)

    started = time.monotonic()
    spec, error = await dash.generate_spec(
        title="T",
        admin_prompt="asosiy ko'rsatkichlarni chiqar",
        parsed=_simple_book(),
    )
    elapsed = time.monotonic() - started

    assert elapsed < 0.1
    assert not dash.is_empty(spec)
    assert "vaqt chegarasidan oshdi" in (error or "")


async def test_slow_ai_returns_requested_banner_in_fallback(monkeypatch):
    """Banner AI timeout sabab bo'sh qolmaydi."""
    import time

    from app.domains.dashboard_files import dashboard as dash

    def _slow_call(_system, _user_msg):
        time.sleep(0.15)
        return {}

    monkeypatch.setattr(dash, "_SPEC_GENERATION_BUDGET_SECONDS", 0.02)
    monkeypatch.setattr(dash, "_call_openai", _slow_call)

    spec, error = await dash.generate_spec(
        title="T",
        admin_prompt="Davr banneri kerak",
        parsed=_parsed_sheet(),
    )
    computed = dash.compute(spec, _parsed_sheet())

    assert "vaqt chegarasidan oshdi" in (error or "")
    assert spec["banners"]
    assert computed["banners"][0]["values"] == {
        "value_1": 300_000_000_000,
        "value_2": 280_000_000_000,
    }


async def test_generated_fallback_banner_is_finally_schema_normalized(monkeypatch):
    """Fallback AI spec kabi validate_spec()ni chetlab o'tmasligi kerak."""
    from app.domains.dashboard_files import dashboard as dash
    from app.domains.dashboard_files.schemas import ReportDashboardSpec

    long_column = (
        "шундан, ер фонди тоифалари бўйича ажратилган ер майдонлари · "
        "майдони"
    )
    parsed = {
        "sheet_name": "Hisobot",
        "row_count": 1,
        "columns": [
            {"name": "Hudud", "type": "text"},
            {"name": long_column, "type": "number"},
        ],
        "rows": [{"Hudud": "JAMI", long_column: 42}],
    }
    monkeypatch.setattr(dash, "_call_openai", lambda _system, _message: {})

    spec, _ = await dash.generate_spec(
        title="T",
        admin_prompt="Davr banneri kerak",
        parsed=parsed,
    )

    ReportDashboardSpec.model_validate(spec)
    assert spec["banners"][0]["columns"][0]["label"] == long_column[:60]


async def test_openai_timeout_returns_banner_fallback_without_raw_error(monkeypatch):
    from app.domains.dashboard_files import dashboard as dash
    from app.shared.openai_client import OpenAIAPIError

    def _timeout(_system, _user_msg):
        raise OpenAIAPIError("The read operation timed out", transient=True)

    monkeypatch.setattr(dash, "_call_openai", _timeout)

    spec, error = await dash.generate_spec(
        title="T",
        admin_prompt="Davr banneri kerak",
        parsed=_parsed_sheet(),
    )

    assert spec["banners"]
    assert error == "AI javobi vaqtida kelmadi — Excel ma'lumotidan avtomatik dashboard yaratildi"


async def test_invalid_ai_json_returns_fallback_without_exposing_internal_error(monkeypatch):
    from app.domains.dashboard_files import dashboard as dash

    monkeypatch.setattr(
        dash,
        "_call_openai",
        lambda _system, _message: (_ for _ in ()).throw(
            ValueError('mini jadval qatori "Eski qator" topilmadi; incomplete JSON response at output limit 6000')
        ),
    )

    spec, error = await dash.generate_spec(
        title="T", admin_prompt="oddiy jadval", parsed=_simple_book()
    )

    assert not dash.is_empty(spec)
    assert error == "AI javobi to'liq olinmadi — Excel ma'lumotidan avtomatik dashboard yaratildi"
    assert "qatori" not in error and "JSON" not in error


async def test_missing_ai_banner_is_added_without_dropping_valid_kpis(monkeypatch):
    """AI qisman javob bersa, banner ham, uning bergan KPI'i ham saqlanadi."""
    from app.domains.dashboard_files import dashboard as dash

    monkeypatch.setattr(
        dash,
        "_call_openai",
        lambda _system, _user_msg: {
            "banners": [],
            "kpis": [{"label": "Reja", "column": "Reja", "aggregate": "sum"}],
            "tables": [],
        },
    )

    spec, error = await dash.generate_spec(
        title="T",
        admin_prompt="Davr banneri kerak",
        parsed=_parsed_sheet(),
    )

    assert error and "banner" in error
    assert spec["banners"]
    assert spec["kpis"][0]["label"] == "Reja"


async def test_employee_prompt_regenerates_and_keeps_the_admin_spec_as_base(monkeypatch):
    """Qo'shimcha ko'rsatma berilganda ta'rif qaytadan tuziladi va mavjud
    ta'rif modelga NAMUNA sifatida beriladi — adminning bloklari yo'qolmasin."""
    from app.domains.dashboard_files import dashboard as dash

    seen: dict = {}

    async def _fake_generate(**kwargs):
        seen.update(kwargs)
        return {
            "kpis": [{
                "label": "Yangi", "sheet": "Tumanlar", "column": "Reja",
                "aggregate": "sum", "unit": "", "tone": "primary",
            }],
            "highlights": [], "charts": [], "notes": [],
        }, None

    monkeypatch.setattr(dash, "generate_spec", _fake_generate)

    book = _simple_book()
    saved = {
        "kpis": [{
            "label": "Jami fakt", "sheet": "Tumanlar", "column": "Fakt",
            "aggregate": "sum", "unit": "", "tone": "primary",
        }],
        "highlights": [], "charts": [], "notes": [],
    }

    spec, _dashboard, error, generated = await dash.build(
        title="T",
        admin_prompt="admin ko'rsatmasi",
        user_prompt="rejani ham ko'rsat",
        parsed=book,
        spec=saved,
        regenerate=True,
    )

    assert generated is True and error is None
    assert seen["user_prompt"] == "rejani ham ko'rsat"
    # Mavjud ta'rif modelga uzatildi.
    assert seen["base_spec"]["kpis"][0]["label"] == "Jami fakt"
    # Model javobi ALMASHTIRMAYDI, BIRLASHTIRADI: avval mavjud bloklar, keyin
    # yangisi. Ilgari model ta'rifning bir qismini qaytarib qolganini tashlab
    # ketsa, bitta blok qo'shdirgan odam boshqasini yo'qotardi.
    assert [k["label"] for k in spec["kpis"]] == ["Jami fakt", "Yangi"]


async def test_edit_block_rewrites_only_the_asked_block(monkeypatch):
    """Bitta elementni promt bilan qayta yozish: modelga FAQAT o'sha blok
    namuna sifatida beriladi va javobdan faqat o'sha turdagi blok olinadi.
    Dashboardning qolgan qismi bu yo'lda umuman ishtirok etmaydi."""
    from app.domains.dashboard_files import dashboard as dash

    seen: dict = {}

    async def _fake_generate(**kwargs):
        seen.update(kwargs)
        return {
            "kpis": [], "highlights": [], "notes": [], "tables": [],
            "charts": [{
                "title": "Yangi diagramma", "sheet": "Tumanlar", "type": "hbar",
                "x_column": "Tuman", "y_columns": ["Fakt"], "aggregate": "sum",
                "unit": "",
            }],
        }, None

    monkeypatch.setattr(dash, "generate_spec", _fake_generate)

    old_chart = {
        "title": "Eski", "sheet": "Tumanlar", "type": "bar",
        "x_column": "Tuman", "y_columns": ["Reja"], "aggregate": "sum", "unit": "",
    }
    block, error = await dash.edit_block(
        kind="charts",
        block=old_chart,
        instruction="gorizontal ustunli qil va faktni ko'rsat",
        title="T",
        admin_prompt="admin ko'rsatmasi",
        parsed=_simple_book(),
    )

    assert error is None
    assert block["type"] == "hbar" and block["y_columns"] == ["Fakt"]
    # Modelga namuna sifatida FAQAT shu blok berildi.
    assert seen["base_spec"]["charts"] == [old_chart]
    assert seen["base_spec"]["kpis"] == [] and seen["base_spec"]["tables"] == []
    # Ko'rsatma matnida qaysi blok ustida ishlash aniq aytilgan.
    assert "diagramma" in seen["user_prompt"]
    assert "gorizontal ustunli qil" in seen["user_prompt"]


async def test_editing_banner_with_ai_keeps_existing_manual_column(monkeypatch):
    from app.domains.dashboard_files import dashboard as dash

    existing = {
        "title": "Eski", "sheet": "Tumanlar", "sheets": ["Tumanlar"],
        "total_row_column": "Tuman", "total_row_value": "Chirchiq",
        "columns": [
            {
                "key": "manual_budget", "label": "Qo'lda budjet",
                "source": "manual", "manual_value": 42.5, "unit": "mlrd",
            },
            {
                "key": "fact", "label": "Amalda", "source": "excel",
                "sheet": "Tumanlar", "row_column": "Tuman",
                "row_value": "Chirchiq", "column": "Fakt",
            },
        ],
        "sectors": [],
    }

    async def _fake_generate(**_kwargs):
        return {
            "banners": [{
                **existing,
                "title": "Yangi nom",
                "columns": [existing["columns"][1]],
            }],
            "kpis": [], "highlights": [], "charts": [], "notes": [], "tables": [],
        }, None

    monkeypatch.setattr(dash, "generate_spec", _fake_generate)

    block, error = await dash.edit_block(
        kind="banners",
        block=existing,
        instruction="sarlavhani o'zgartir",
        title="T",
        admin_prompt="",
        parsed=_simple_book(),
    )

    assert error is None and block["title"] == "Yangi nom"
    assert block["columns"][0] == existing["columns"][0]
    # Endpoint `edit_block`dan keyin butun specni yana tekshiradi; shu ikkinchi
    # bosqich ham foydalanuvchi qiymatini saqlashi shart.
    effective, rejects = dash.validate_spec(
        {"banners": [block]}, _simple_book(), trusted=True
    )
    assert rejects == []
    assert effective["banners"][0]["columns"][0]["manual_value"] == 42.5


async def test_edit_block_reports_when_the_model_returns_nothing(monkeypatch):
    """Model so'ralgan turdagi blokni bermasa — blok o'zgarmaydi va sabab
    qaytariladi. Jimgina «hech narsa bo'lmadi» eng yomon variant edi."""
    from app.domains.dashboard_files import dashboard as dash

    async def _empty(**_kwargs):
        return {"kpis": [], "highlights": [], "charts": [], "notes": [], "tables": []}, None

    monkeypatch.setattr(dash, "generate_spec", _empty)

    block, error = await dash.edit_block(
        kind="tables",
        block=None,
        instruction="mini jadval qo'sh",
        title="T",
        admin_prompt="",
        parsed=_simple_book(),
    )
    assert block is None and error and "mini jadval" in error


def test_base_spec_block_tells_the_model_to_keep_existing_blocks():
    from app.domains.dashboard_files import dashboard as dash

    text = dash._base_spec_block({"kpis": [{"label": "Jami"}], "highlights": [], "charts": []})
    assert "SAQLAB QOL" in text and "Jami" in text
    # Bo'sh ta'rif promtga umuman qo'shilmaydi.
    assert dash._base_spec_block({"kpis": [], "highlights": [], "charts": []}) == ""
    assert dash._base_spec_block(None) == ""


# ── aniq qator qiymati ───────────────────────────────────────────────────────


def test_kpi_can_take_one_exact_row_value():
    """«Chirchiq tumanining fakti» — jamlama emas, aynan o'sha katak.

    Ilgari faqat sum/avg/max/min bor edi, shuning uchun bitta qatorning
    qiymatini ko'rsatishning iloji yo'q edi.
    """
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    spec, rejects = dash.validate_spec(
        {"kpis": [
            {"label": "Chirchiq fakti", "sheet": "Tumanlar", "column": "Fakt",
             "aggregate": "first", "row_column": "Tuman", "row_value": "Chirchiq"},
            # Bo'sh joy va katta-kichik harf farq qilmaydi.
            {"label": "Angren rejasi", "sheet": "Tumanlar", "column": "Reja",
             "aggregate": "first", "row_column": "Tuman", "row_value": "  angren "},
        ]},
        book,
    )
    assert rejects == []

    values = {k["label"]: k["value"] for k in dash.compute(spec, book)["kpis"]}
    assert values == {"Chirchiq fakti": 13400, "Angren rejasi": 9000}


def test_kpi_without_a_row_filter_still_aggregates_the_whole_column():
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    spec, _ = dash.validate_spec(
        {"kpis": [{"label": "Jami", "sheet": "Tumanlar", "column": "Fakt", "aggregate": "sum"}]},
        book,
    )
    assert spec["kpis"][0]["row_column"] == ""
    assert dash.compute(spec, book)["kpis"][0]["value"] == 13400 + 6100 + 7050


def test_kpi_row_filter_is_dropped_when_the_row_column_is_unknown():
    """Noto'g'ri ustun butun blokni yo'qotmaydi — filtr tushadi, sabab qaytadi."""
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    spec, rejects = dash.validate_spec(
        {"kpis": [{"label": "X", "sheet": "Tumanlar", "column": "Fakt", "aggregate": "sum",
                   "row_column": "Bunday ustun yo'q", "row_value": "Chirchiq"}]},
        book,
    )
    assert spec["kpis"] and spec["kpis"][0]["row_column"] == ""
    assert rejects


def test_kpi_row_value_that_matches_nothing_yields_zero():
    """Mos qator topilmasa 0 chiqadi — blok yo'qolmaydi, admin xatoni ko'radi."""
    from app.domains.dashboard_files import dashboard as dash

    book = _simple_book()
    spec, _ = dash.validate_spec(
        {"kpis": [{"label": "Yo'q", "sheet": "Tumanlar", "column": "Fakt",
                   "aggregate": "first", "row_column": "Tuman", "row_value": "Toshkent"}]},
        book,
    )
    assert dash.compute(spec, book)["kpis"][0]["value"] == 0


# ── qator oralig'i va yig'indi qatorlari ─────────────────────────────────────


def _hokimlik_sheet():
    """Haqiqiy hokimlik jadvaliga o'xshash: o'rtada takrorlangan sarlavha,
    oxirida viloyat va «Жами» qatorlari."""
    import io

    from openpyxl import Workbook

    from app.domains.data_reports.excel import parse_workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Hududlar"
    ws.append(["Ҳудуд номи", "Режа", "Факт"])
    for row in [("Chirchiq", 12000, 13400), ("Angren", 9000, 6100), ("Bekobod", 7000, 7050)]:
        ws.append(row)
    ws.append(["Ҳудуд номи", None, None])          # takrorlangan sarlavha
    ws.append(["Yangiyo'l", 15000, 9800])
    ws.append(["Toshkent viloyati", 43000, 36350])  # viloyat yig'indisi
    ws.append(["Жами", 43000, 36350])               # umumiy yig'indi
    buf = io.BytesIO()
    wb.save(buf)
    return parse_workbook(buf.getvalue())


def test_totals_and_repeated_headers_are_left_out_by_default():
    """«Жами» va «Toshkent viloyati» tumanlar bilan bir qatorda solishtirilsa
    diagramma ma'nosini yo'qotadi, KPI esa ikki barobar oshib ketadi."""
    from app.domains.dashboard_files import dashboard as dash

    book = _hokimlik_sheet()
    spec, _ = dash.validate_spec(
        {
            "kpis": [{"label": "Jami fakt", "sheet": "Hududlar", "column": "Факт",
                      "aggregate": "sum"}],
            "highlights": [{"title": "Eng yaxshi", "sheet": "Hududlar",
                            "category_column": "Ҳудуд номи", "value_column": "Факт",
                            "direction": "best", "limit": 10}],
            "charts": [{"title": "Hududlar", "sheet": "Hududlar", "type": "bar",
                        "x_column": "Ҳудуд номи", "y_columns": ["Факт"],
                        "aggregate": "sum"}],
        },
        book,
    )
    out = dash.compute(spec, book)

    assert out["kpis"][0]["value"] == 13400 + 6100 + 7050 + 9800
    names = [p["x"] for p in out["charts"][0]["data"]]
    assert names == ["Chirchiq", "Angren", "Bekobod", "Yangiyo'l"]
    assert "Жами" not in [i["name"] for i in out["highlights"][0]["items"]]


def test_skip_totals_can_be_turned_off():
    from app.domains.dashboard_files import dashboard as dash

    book = _hokimlik_sheet()
    spec, _ = dash.validate_spec(
        {"charts": [{"title": "Hammasi", "sheet": "Hududlar", "type": "bar",
                     "x_column": "Ҳудуд номи", "y_columns": ["Факт"],
                     "aggregate": "sum", "skip_totals": False}]},
        book,
    )
    names = [p["x"] for p in dash.compute(spec, book)["charts"][0]["data"]]
    assert "Жами" in names and "Toshkent viloyati" in names
    # Takrorlangan sarlavha baribir chiqmaydi: unda o'lchov qiymati yo'q.
    assert "Ҳудуд номи" not in names


def test_explicit_row_range_wins():
    from app.domains.dashboard_files import dashboard as dash

    book = _hokimlik_sheet()
    spec, _ = dash.validate_spec(
        {"charts": [{"title": "1-3", "sheet": "Hududlar", "type": "bar",
                     "x_column": "Ҳудуд номи", "y_columns": ["Факт"],
                     "aggregate": "sum", "row_from": 1, "row_to": 3}]},
        book,
    )
    assert [p["x"] for p in dash.compute(spec, book)["charts"][0]["data"]] == [
        "Chirchiq", "Angren", "Bekobod",
    ]


def test_a_sheet_that_really_compares_regions_keeps_every_row():
    """Filtr faqat KAMCHILIKNI olib tashlaydi: viloyatlar solishtirilayotgan
    jadval bo'shab qolmasligi kerak."""
    import io

    from openpyxl import Workbook

    from app.domains.data_reports.excel import parse_workbook
    from app.domains.dashboard_files import dashboard as dash

    wb = Workbook()
    ws = wb.active
    ws.title = "V"
    ws.append(["Hudud", "Fakt"])
    for row in [("Toshkent viloyati", 100), ("Samarqand viloyati", 90), ("Buxoro viloyati", 80)]:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    book = parse_workbook(buf.getvalue())

    spec, _ = dash.validate_spec(
        {"charts": [{"title": "V", "sheet": "V", "type": "bar", "x_column": "Hudud",
                     "y_columns": ["Fakt"], "aggregate": "sum"}]},
        book,
    )
    assert len(dash.compute(spec, book)["charts"][0]["data"]) == 3
