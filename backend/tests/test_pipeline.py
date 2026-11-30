"""The pipeline, against a real database.

Covers what unit tests could not: that DashboardItem -> DashboardSubmission ->
APPROVED actually persists, and that the ticket projection derives the right
rows from it. These are the semantics the extraction was most at risk of
breaking silently, because none of them raise when wrong — they just show the
wrong thing on a dashboard.

Needs TEST_DATABASE_URL; see conftest.py.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.domains.dashboard_files import service as svc
from app.domains.dashboard_files.models import (
    DashboardItem,
    DashboardItemCategory,
    DashboardPeriod,
    DashboardSubmission,
    SubmissionStatus,
)
from tests.conftest import requires_db

pytestmark = requires_db


async def _item(db, *, assignee, creator, category=None, title="Oylik hisobot",
                period=DashboardPeriod.MONTHLY, sort_order=0):
    item = DashboardItem(
        id=uuid.uuid4(), title=title, assignee_id=assignee.id, created_by=creator.id,
        period=period,
        category_id=category.id if category else None, sort_order=sort_order,
        is_active=True,
    )
    db.add(item)
    await db.commit()
    return item


async def _submission(db, item, author, *, status=SubmissionStatus.APPROVED,
                      title="Mart", created_at=None, approved_at=None):
    sub = DashboardSubmission(
        id=uuid.uuid4(), item_id=item.id, author_id=author.id, title=title,
        minio_key=f"subs/{uuid.uuid4()}.xlsx", filename="hisobot.xlsx",
        size_bytes=2048, summary_text="Reja 450, amalda 417.",
        status=status, approved_at=approved_at or datetime.now(timezone.utc),
        dashboard={"kpis": [{"label": "Reja", "value": 450.0}]},
    )
    if created_at is not None:
        sub.created_at = created_at
    db.add(sub)
    await db.commit()
    return sub


async def test_item_and_submission_persist(db, admin, xodim):
    """The schema actually accepts the pipeline's rows — JSONB included."""
    item = await _item(db, assignee=xodim, creator=admin)
    sub = await _submission(db, item, xodim)

    loaded = await db.get(DashboardSubmission, sub.id)
    assert loaded.status is SubmissionStatus.APPROVED
    assert loaded.dashboard["kpis"][0]["value"] == 450.0, "JSONB must round-trip"
    assert loaded.item_id == item.id


async def test_one_ticket_per_item_even_with_many_approvals(db, admin, xodim):
    """THE load-bearing rule.

    A daily item approved three times must still produce ONE card. Drop the
    dedup in approved_tickets and the dashboard fills with copies of the same
    report — with no error anywhere.
    """
    item = await _item(db, assignee=xodim, creator=admin, period=DashboardPeriod.DAILY)
    now = datetime.now(timezone.utc)
    for i, title in enumerate(["Yanvar", "Fevral", "Mart"]):
        await _submission(db, item, xodim, title=title,
                          created_at=now - timedelta(days=3 - i),
                          approved_at=now - timedelta(days=3 - i))

    rows = await svc.approved_tickets(db, uncategorized=True, assignee_ids={xodim.id})
    assert len(rows) == 1, f"expected one card per item, got {len(rows)}"
    submission, returned_item = rows[0]
    assert returned_item.id == item.id
    assert submission.title == "Mart", "the newest approval must win"


async def test_unapproved_submissions_never_become_tickets(db, admin, xodim):
    item = await _item(db, assignee=xodim, creator=admin)
    await _submission(db, item, xodim, status=SubmissionStatus.ANALYSED)

    rows = await svc.approved_tickets(db, uncategorized=True, assignee_ids={xodim.id})
    assert rows == [], "a summary still being edited is not published"


async def test_uncategorised_is_a_real_bucket_not_an_error(db, admin, xodim):
    """GET /tickets with no params returns ONLY uncategorised items.

    Easy to mistake for a bug and 'fix' into returning everything; the frontend
    relies on the narrow default.
    """
    cat = DashboardItemCategory(id=uuid.uuid4(), name="Moliya", created_by=admin.id)
    db.add(cat)
    await db.commit()

    plain = await _item(db, assignee=xodim, creator=admin, title="Kategoriyasiz")
    filed = await _item(db, assignee=xodim, creator=admin, title="Moliyaviy", category=cat)
    await _submission(db, plain, xodim)
    await _submission(db, filed, xodim)

    default = await svc.approved_tickets(db, uncategorized=True, assignee_ids={xodim.id})
    assert [i.title for _, i in default] == ["Kategoriyasiz"]

    everything = await svc.approved_tickets(db, uncategorized=False, assignee_ids={xodim.id})
    assert len(everything) == 2


async def test_category_tiles_count_items_not_submissions(db, admin, xodim):
    """Three uploads against one item is one report, not three."""
    cat = DashboardItemCategory(id=uuid.uuid4(), name="Moliya", created_by=admin.id)
    db.add(cat)
    await db.commit()
    item = await _item(db, assignee=xodim, creator=admin, category=cat)
    now = datetime.now(timezone.utc)
    for i in range(3):
        await _submission(db, item, xodim, title=f"v{i}", created_at=now - timedelta(days=i))

    counts = await svc.ticket_category_counts(db, assignee_ids={xodim.id})
    by_name = {name: n for _, name, n in counts}
    assert by_name.get("Moliya") == 1, f"expected 1 report, got {by_name}"


async def test_category_with_no_approved_summary_shows_no_tile(db, admin, xodim):
    """An empty tile is a dead end — it is omitted rather than shown as zero."""
    cat = DashboardItemCategory(id=uuid.uuid4(), name="Bo'sh", created_by=admin.id)
    db.add(cat)
    await db.commit()
    item = await _item(db, assignee=xodim, creator=admin, category=cat)
    await _submission(db, item, xodim, status=SubmissionStatus.ANALYSED)

    counts = await svc.ticket_category_counts(db, assignee_ids={xodim.id})
    assert "Bo'sh" not in {name for _, name, _ in counts}


async def test_reorder_persists_sort_order(db, admin, xodim):
    a = await _item(db, assignee=xodim, creator=admin, title="A", sort_order=0)
    b = await _item(db, assignee=xodim, creator=admin, title="B", sort_order=1)

    await svc.reorder_tickets(db, item_ids=[b.id, a.id], category_id=None, uncategorized=True)

    rows = (await db.execute(select(DashboardItem).order_by(DashboardItem.sort_order))).scalars().all()
    assert [r.title for r in rows] == ["B", "A"]


async def test_reorder_rejects_a_cross_category_id_list(db, admin, xodim):
    cat = DashboardItemCategory(id=uuid.uuid4(), name="Moliya", created_by=admin.id)
    db.add(cat)
    await db.commit()
    plain = await _item(db, assignee=xodim, creator=admin, title="Kategoriyasiz")
    filed = await _item(db, assignee=xodim, creator=admin, title="Moliyaviy", category=cat)

    with pytest.raises(svc.DashboardFilesError):
        await svc.reorder_tickets(
            db, item_ids=[plain.id, filed.id], category_id=None, uncategorized=True
        )


async def test_pending_items_for_drives_the_telegram_reminder(db, admin, xodim):
    """What the bot lists and the celery sweep nags about."""
    owed = await _item(db, assignee=xodim, creator=admin, title="Topshirilmagan")
    done = await _item(db, assignee=xodim, creator=admin, title="Topshirilgan")
    await _submission(db, done, xodim)

    pending = await svc.pending_items_for(db, xodim.id)
    titles = {i.title for i in pending}
    assert "Topshirilmagan" in titles
    assert "Topshirilgan" not in titles, "an answered item must stop nagging"
