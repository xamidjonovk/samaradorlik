"""Mini App initData verification + message formatting (no DB, no network).

The HMAC check is the whole security boundary of `/telegram/miniapp/auth`, so
it is exercised against payloads built with the real algorithm rather than
fixtures — a fixture would freeze whatever the implementation happened to do.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import pytest

from app.domains.telegram import format as fmt, keyboards, miniapp

BOT_TOKEN = "123456:TEST-TOKEN"


def _sign(fields: dict, token: str = BOT_TOKEN) -> str:
    """Build a correctly-signed initData string, exactly as Telegram would."""
    check = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    signature = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode({**fields, "hash": signature})


def _payload(tg_id: int = 424242, auth_date: int | None = None) -> dict:
    return {
        "auth_date": str(auth_date if auth_date is not None else int(time.time())),
        "query_id": "AAF-test",
        "user": json.dumps({"id": tg_id, "first_name": "Ali"}, separators=(",", ":")),
    }


# ---- signature -------------------------------------------------------------


def test_valid_init_data_round_trips():
    fields = miniapp.verify_init_data(_sign(_payload()), BOT_TOKEN)
    assert miniapp.telegram_user_id(fields) == 424242


def test_tampered_field_is_rejected():
    """Flipping a signed value must invalidate the payload."""
    raw = _sign(_payload(tg_id=1))
    forged = raw.replace("%22id%22%3A1", "%22id%22%3A2")
    assert forged != raw
    with pytest.raises(miniapp.InitDataError):
        miniapp.verify_init_data(forged, BOT_TOKEN)


def test_signature_from_another_bot_is_rejected():
    with pytest.raises(miniapp.InitDataError):
        miniapp.verify_init_data(_sign(_payload(), token="999:OTHER"), BOT_TOKEN)


def test_missing_hash_is_rejected():
    with pytest.raises(miniapp.InitDataError):
        miniapp.verify_init_data(urlencode(_payload()), BOT_TOKEN)


def test_empty_init_data_is_rejected():
    with pytest.raises(miniapp.InitDataError):
        miniapp.verify_init_data("", BOT_TOKEN)


def test_unconfigured_token_is_rejected():
    """An empty bot token must never validate — not even an empty signature."""
    with pytest.raises(miniapp.InitDataError):
        miniapp.verify_init_data(_sign(_payload()), "")


def test_signature_field_is_excluded_from_check_string():
    """Clients that send Telegram's Ed25519 `signature` must still verify."""
    fields = _payload()
    signed = _sign(fields)
    assert "signature=abc" not in signed
    with_sig = signed + "&signature=abc"
    assert miniapp.verify_init_data(with_sig, BOT_TOKEN)


# ---- freshness -------------------------------------------------------------


def test_stale_init_data_is_rejected():
    old = int(time.time()) - 7200
    with pytest.raises(miniapp.InitDataError):
        miniapp.verify_init_data(_sign(_payload(auth_date=old)), BOT_TOKEN, max_age_sec=3600)


def test_fresh_init_data_passes_age_check():
    recent = int(time.time()) - 60
    assert miniapp.verify_init_data(
        _sign(_payload(auth_date=recent)), BOT_TOKEN, max_age_sec=3600
    )


def test_age_check_is_skipped_when_no_max_age():
    old = int(time.time()) - 10**6
    assert miniapp.verify_init_data(_sign(_payload(auth_date=old)), BOT_TOKEN)


def test_user_payload_must_be_present():
    fields = {"auth_date": str(int(time.time()))}
    verified = miniapp.verify_init_data(_sign(fields), BOT_TOKEN)
    with pytest.raises(miniapp.InitDataError):
        miniapp.telegram_user_id(verified)


# ---- formatting ------------------------------------------------------------


class _FakeTask:
    """Minimal stand-in — `format` only reads attributes, never the session."""

    def __init__(self, title="Hisobot", deadline=None, status="assigned"):
        self.id = None
        self.title = title
        self.description = None
        self.status = status
        self.priority = "high"
        self.type = "simple"
        self.deadline = deadline
        self.creator = None


def test_html_entities_in_task_title_are_escaped():
    """An unescaped `<` would make Telegram reject the whole sendMessage."""
    card = fmt.task_card(_FakeTask(title="A <b>& B</b>"))
    assert "&lt;b&gt;" in card and "&amp;" in card
    # The layout's own bold tags survive.
    assert card.startswith("📌 <b>")


def test_notification_card_keeps_title_for_known_event():
    card = fmt.notification_card(
        event_type="task.assigned", title="Sarlavha", body="Matn"
    )
    assert "Yangi topshiriq" in card  # banner from the event
    assert "Sarlavha" in card and "Matn" in card


def test_notification_card_does_not_repeat_unknown_event_title():
    card = fmt.notification_card(event_type="tg.unknown", title="Sarlavha", body="")
    assert card.count("Sarlavha") == 1


def test_notification_card_never_exceeds_api_cap():
    card = fmt.notification_card(
        event_type="task.assigned", title="T" * 500, body="x" * 9000
    )
    assert len(card) <= fmt.MAX_MESSAGE_CHARS


def test_deadline_line_signals_urgency():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert "🔴" in fmt.deadline_line(now - timedelta(hours=1), now)
    assert "🟠" in fmt.deadline_line(now + timedelta(hours=2), now)
    assert "🟡" in fmt.deadline_line(now + timedelta(hours=12), now)
    assert "⏰" in fmt.deadline_line(now + timedelta(days=5), now)
    assert fmt.deadline_line(None, now) is None


def test_humanize_left_reads_naturally():
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert fmt.humanize_left(now + timedelta(minutes=20), now) == "20 daqiqa qoldi"
    assert fmt.humanize_left(now + timedelta(hours=5), now) == "5 soat qoldi"
    assert fmt.humanize_left(now + timedelta(days=3), now) == "3 kun qoldi"
    assert fmt.humanize_left(now - timedelta(minutes=1), now) == "muddat oʻtgan"


def test_naive_datetime_is_treated_as_utc():
    """Postgres returns aware values, but unflushed rows can be naive."""
    now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
    assert fmt.humanize_left(datetime(2026, 1, 1, 15, 0), now) == "3 soat qoldi"


# ---- keyboards -------------------------------------------------------------


def test_nav_callbacks_fit_the_64_byte_cap():
    for data in (
        keyboards.nav(keyboards.CB_LIST, "12"),
        keyboards.nav(keyboards.CB_MENU),
        keyboards.nav(keyboards.CB_PICK, "168"),
    ):
        assert len(data.encode()) <= 64


def test_nav_callbacks_parse_back():
    verb, task_id, arg = keyboards.parse_cb(keyboards.nav(keyboards.CB_LIST, "3"))
    assert (verb, arg) == (keyboards.CB_LIST, "3")
    assert task_id.int == 0


def test_miniapp_button_omitted_without_https_origin(monkeypatch):
    """A non-HTTPS origin must yield no button rather than one that fails on tap."""
    monkeypatch.setattr(keyboards.settings, "TELEGRAM_MINIAPP_URL", "http://localhost:3000")
    assert keyboards.miniapp_button("Ochish") is None

    monkeypatch.setattr(keyboards.settings, "TELEGRAM_MINIAPP_URL", "https://kotibiyat.uz")
    button = keyboards.miniapp_button("Ochish", "/tasks")
    assert button == {"text": "Ochish", "web_app": {"url": "https://kotibiyat.uz/tasks"}}


def test_main_menu_hides_create_without_permission():
    labels = [
        b["text"]
        for row in keyboards.main_menu(can_create=False)["inline_keyboard"]
        for b in row
    ]
    assert not any("Yangi topshiriq" in t for t in labels)

    labels = [
        b["text"]
        for row in keyboards.main_menu(can_create=True)["inline_keyboard"]
        for b in row
    ]
    assert any("Yangi topshiriq" in t for t in labels)


def test_task_list_pagination_buttons():
    tasks = [_FakeTask() for _ in range(3)]
    for t, n in zip(tasks, range(3)):
        t.id = __import__("uuid").UUID(int=n)

    first = keyboards.task_list_keyboard(tasks, page=0, has_next=True)
    labels = [b["text"] for row in first["inline_keyboard"] for b in row]
    assert "⬅️ Oldingi" not in labels and "Keyingi ➡️" in labels

    middle = keyboards.task_list_keyboard(tasks, page=2, has_next=False)
    labels = [b["text"] for row in middle["inline_keyboard"] for b in row]
    assert "⬅️ Oldingi" in labels and "Keyingi ➡️" not in labels


def test_strip_html_is_the_plain_text_fallback():
    """Order matters: tags first, then entities — or an escaped tag revives."""
    rendered = fmt.task_card(_FakeTask(title="A <b>x</b>"))
    plain = fmt.strip_html(rendered)
    assert "<" not in plain.replace("A <b>x</b>", "")
    assert "A <b>x</b>" in plain
    assert "📌" in plain
