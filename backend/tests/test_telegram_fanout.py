"""Telegram notification fan-out (samaradorlik-0z6.6 / TGP2-6).

Drives the publisher handler directly with NotificationEvents. The Telegram
sender's network edge is stubbed; policy, preferences, link lookup and the
event allowlist all run for real.
"""
from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete, select

import app.shared.db.registry  # noqa: F401 — configure all ORM mappers
from app.domains.notifications.models import (
    NotificationChannel,
    NotificationPreference,
    NotificationType,
    UserNotificationPrefs,
)
from app.domains.telegram import consumer, sender
from app.domains.users.models import User
from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.shared.notifications.events import NotificationEvent

pytestmark = pytest.mark.asyncio

TG_ID = 990001


@pytest.fixture
def sent(monkeypatch):
    calls: list[tuple[int, str, dict | None]] = []

    async def _fake_post(chat_id, text, reply_markup):
        calls.append((chat_id, text, reply_markup))

    monkeypatch.setattr(sender, "_post_message", _fake_post)
    monkeypatch.setattr(sender.settings, "TELEGRAM_BOT_TOKEN", "test-token")
    return calls


@pytest.fixture
async def linked_user():
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=uid, username=f"fan_{uid.hex[:6]}",
                email=f"fan_{uid.hex[:6]}@t.test", full_name="FanoutUser",
                hashed_password="x", role=Role.XODIM, score=0,
                is_active=True, telegram_user_id=TG_ID,
            )
        )
        await db.commit()

    yield uid

    async with AsyncSessionLocal() as db:
        await db.execute(
            delete(NotificationPreference).where(NotificationPreference.user_id == uid)
        )
        await db.execute(
            delete(UserNotificationPrefs).where(UserNotificationPrefs.user_id == uid)
        )
        await db.execute(delete(User).where(User.id == uid))
        await db.commit()


def _event(user_id: uuid.UUID, event_type: str, notif_type: str) -> NotificationEvent:
    return NotificationEvent(
        user_id=user_id,
        notif_type=notif_type,
        event_type=event_type,
        title="Sarlavha",
        body="Matn",
        data={},
    )


@pytest.mark.parametrize(
    "event_type,notif_type",
    [
        ("task.assigned", "task_assigned"),
        ("task.deadline_48h", "deadline_48h"),
        ("task.deadline_24h", "deadline_24h"),
        ("task.at_risk_unstarted", "task_at_risk_unstarted"),
        ("task.response_irrelevant", "response_irrelevant"),
    ],
)
async def test_each_event_type_fans_out(linked_user, sent, event_type, notif_type):
    async with AsyncSessionLocal() as db:
        await consumer._handle(db, _event(linked_user, event_type, notif_type))

    assert len(sent) == 1
    chat_id, text, _ = sent[0]
    assert chat_id == TG_ID
    assert "Sarlavha" in text


async def test_unlisted_event_is_not_mirrored(linked_user, sent):
    """Telegram is an allowlist — an unlisted event stays off the chat.

    The allowlist now covers every event type the domains emit, so this uses a
    synthetic one: the property under test is that opting in is explicit, not
    that any particular product event is excluded.
    """
    async with AsyncSessionLocal() as db:
        await consumer._handle(
            db, _event(linked_user, "task.not_a_real_event", "new_comment")
        )
    assert sent == []


async def test_unlinked_user_is_skipped(sent):
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=uid, username=f"nl_{uid.hex[:6]}",
                email=f"nl_{uid.hex[:6]}@t.test", full_name="NoLink",
                hashed_password="x", role=Role.XODIM, score=0, is_active=True,
            )
        )
        await db.commit()
    try:
        async with AsyncSessionLocal() as db:
            await consumer._handle(db, _event(uid, "task.assigned", "task_assigned"))
        assert sent == []
    finally:
        async with AsyncSessionLocal() as db:
            await db.execute(delete(User).where(User.id == uid))
            await db.commit()


async def test_channel_toggle_off_suppresses(linked_user, sent):
    async with AsyncSessionLocal() as db:
        db.add(
            NotificationPreference(
                user_id=linked_user,
                event_type=NotificationType.TASK_ASSIGNED,
                channel=NotificationChannel.TELEGRAM,
                enabled=False,
            )
        )
        await db.commit()

    async with AsyncSessionLocal() as db:
        await consumer._handle(db, _event(linked_user, "task.assigned", "task_assigned"))

    assert sent == []


async def test_channel_toggle_on_delivers(linked_user, sent):
    """An explicit enabled row behaves like the absent-row default."""
    async with AsyncSessionLocal() as db:
        db.add(
            NotificationPreference(
                user_id=linked_user,
                event_type=NotificationType.TASK_ASSIGNED,
                channel=NotificationChannel.TELEGRAM,
                enabled=True,
            )
        )
        await db.commit()

    async with AsyncSessionLocal() as db:
        await consumer._handle(db, _event(linked_user, "task.assigned", "task_assigned"))

    assert len(sent) == 1


async def test_toggle_is_per_channel(linked_user, sent):
    """Disabling PUSH must not silence Telegram."""
    async with AsyncSessionLocal() as db:
        db.add(
            NotificationPreference(
                user_id=linked_user,
                event_type=NotificationType.TASK_ASSIGNED,
                channel=NotificationChannel.PUSH,
                enabled=False,
            )
        )
        await db.commit()

    async with AsyncSessionLocal() as db:
        await consumer._handle(db, _event(linked_user, "task.assigned", "task_assigned"))

    assert len(sent) == 1


async def test_quiet_hours_suppresses(linked_user, sent, monkeypatch):
    monkeypatch.setattr(
        sender, "collect_quiet_delays", lambda now, policy, prefs: [object()]
    )
    async with AsyncSessionLocal() as db:
        await consumer._handle(db, _event(linked_user, "task.assigned", "task_assigned"))
    assert sent == []


async def test_delivery_failure_does_not_raise(linked_user, monkeypatch):
    """A Telegram outage must not break the transaction that emitted the event."""
    async def _boom(chat_id, text, reply_markup):
        raise RuntimeError("telegram down")

    monkeypatch.setattr(sender, "_post_message", _boom)
    monkeypatch.setattr(sender.settings, "TELEGRAM_BOT_TOKEN", "test-token")

    async with AsyncSessionLocal() as db:
        await consumer._handle(db, _event(linked_user, "task.assigned", "task_assigned"))


def test_install_registers_handler_idempotently():
    """install() attaches the fan-out, and re-running it does not duplicate it.

    Registration state is global and another test module calls
    `publisher.reset_handlers()`, so this asserts on install()'s behaviour from
    a known-clean registry rather than on whatever the session happens to hold.
    """
    from app.shared.notifications import publisher

    saved = list(publisher._handlers)
    try:
        publisher.reset_handlers()
        consumer.install()
        assert consumer._handle in publisher._handlers
        consumer.install()
        assert publisher._handlers.count(consumer._handle) == 1
    finally:
        publisher.reset_handlers()
        for handler in saved:
            publisher.register_handler(handler)


async def test_dashboard_item_event_is_mirrored(linked_user, sent):
    """Regression: both dashboard nags emit `dashboard.item_due`, and the event
    was missing from the allowlist — the assignee got the in-app row and
    nothing at all in the chat."""
    async with AsyncSessionLocal() as db:
        await consumer._handle(
            db,
            NotificationEvent(
                user_id=linked_user,
                notif_type="dashboard_item_due",
                event_type="dashboard.item_due",
                title="Yangi maʼlumot topshirigʻi: Oylik savdo",
                body="Har oy Excel fayl yuklang.",
                data={"item_id": str(uuid.uuid4()), "kind": "dashboard_item"},
            ),
        )

    assert len(sent) == 1
    _, text, _ = sent[0]
    assert "Dashboard" in text
    assert "Oylik savdo" in text


async def test_dashboard_item_card_links_to_the_upload_page(
    linked_user, sent, monkeypatch
):
    """The one button on the card opens the form that answers it, not /home."""
    from app.domains.telegram import keyboards

    monkeypatch.setattr(
        keyboards.settings, "TELEGRAM_MINIAPP_URL", "https://example.test"
    )

    async with AsyncSessionLocal() as db:
        await consumer._handle(
            db,
            NotificationEvent(
                user_id=linked_user,
                notif_type="dashboard_item_due",
                event_type="dashboard.item_due",
                title="Muddat yaqinlashmoqda: Oylik savdo",
                body="Davr tugashiga 2 soat qoldi.",
                data={"item_id": str(uuid.uuid4()), "kind": "dashboard_item"},
            ),
        )

    _, _, markup = sent[0]
    url = markup["inline_keyboard"][0][0]["web_app"]["url"]
    assert url == "https://example.test/dashboard-files"
