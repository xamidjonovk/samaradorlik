"""Telegram message presentation — one place for every outbound string.

Both the notification fan-out (`consumer`/`sender`) and the interactive bot
(`bot`) render through here, so a notification card and the card the user pulls
up with a button look identical. Splitting presentation out of those modules is
what keeps that true: previously the fan-out sent bare `title\\n\\nbody` while the
bot built its own layout, and the two drifted.

Everything is HTML `parse_mode`, not Markdown: Telegram's legacy Markdown
breaks on unescaped `_`/`*` inside user-supplied task titles, which silently
turns a whole notification into a 400 from the API. HTML needs only the three
entity escapes in `esc`, so any task title survives.

Times render in Asia/Tashkent, matching the notification policy's quiet-hours
timezone and what users see in the web UI.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Tashkent")

#: Telegram rejects sendMessage bodies over 4096 UTF-16 code units.
MAX_MESSAGE_CHARS = 4096

#: A horizontal rule under the headline. Telegram has no real separator, and a
#: run of box-drawing characters is the conventional stand-in.
RULE = "━━━━━━━━━━━━━━━"


def esc(text: object) -> str:
    """Escape the three characters Telegram's HTML parser treats as markup."""
    return (
        str(text if text is not None else "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def clip(text: str, limit: int) -> str:
    """Trim to `limit` characters with an ellipsis, never mid-entity.

    Called on the *raw* value before escaping — clipping escaped HTML could cut
    an `&amp;` in half and produce a body Telegram refuses to parse.
    """
    text = text or ""
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def fit(text: str) -> str:
    """Last-resort truncation of a fully-rendered message to the API cap."""
    if len(text) <= MAX_MESSAGE_CHARS:
        return text
    return text[: MAX_MESSAGE_CHARS - 1] + "…"


_TAG_RE = re.compile(r"<[^>]+>")
_ENTITIES = (("&lt;", "<"), ("&gt;", ">"), ("&amp;", "&"))


def strip_html(text: str) -> str:
    """Flatten a rendered card to plain text.

    The fallback for a `parse_mode=HTML` send Telegram rejects: dropping the
    formatting is always better than dropping the notification. Entities are
    unescaped after the tags are removed, in that order — doing it the other
    way round would turn an escaped `&lt;b&gt;` from a task title into a real
    tag and re-introduce the very markup being removed.
    """
    out = _TAG_RE.sub("", text or "")
    for entity, char in _ENTITIES:
        out = out.replace(entity, char)
    return out


# ---------------------------------------------------------------------------
# Time
# ---------------------------------------------------------------------------


def _aware(dt: datetime) -> datetime:
    """Treat a naive datetime as UTC — the DB hands both shapes back."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def dt_local(dt: datetime) -> str:
    return _aware(dt).astimezone(TZ).strftime("%d.%m.%Y %H:%M")


def humanize_left(dt: datetime, now: datetime | None = None) -> str:
    """"3 kun qoldi" / "2 soat qoldi" / "muddat oʻtgan" for a deadline."""
    now = now or datetime.now(timezone.utc)
    delta = _aware(dt) - _aware(now)
    seconds = int(delta.total_seconds())
    if seconds <= 0:
        return "muddat oʻtgan"
    if seconds < 3600:
        return f"{max(1, seconds // 60)} daqiqa qoldi"
    if seconds < 86400:
        return f"{seconds // 3600} soat qoldi"
    return f"{seconds // 86400} kun qoldi"


def deadline_line(dt: datetime | None, now: datetime | None = None) -> str | None:
    """One "⏰ Muddat: …" line, or None when the task has no deadline.

    The urgency emoji is derived from the time actually left rather than the
    event that produced the message, so a card pulled up by a button carries
    the same signal a deadline reminder would.
    """
    if dt is None:
        return None
    now = now or datetime.now(timezone.utc)
    left = (_aware(dt) - _aware(now)).total_seconds()
    icon = "⏰"
    if left <= 0:
        icon = "🔴"
    elif left < 6 * 3600:
        icon = "🟠"
    elif left < 24 * 3600:
        icon = "🟡"
    return f"{icon} <b>Muddat:</b> {esc(dt_local(dt))} · {esc(humanize_left(dt, now))}"


# ---------------------------------------------------------------------------
# Enum labels (Uzbek latin, matching the web UI)
# ---------------------------------------------------------------------------

#: Keyed by `TaskStatus.value`. BLOCKED never appears on `Task.status` (it is a
#: per-executor value — see the enum's own note) but is listed so iterating the
#: enum to build a label map cannot KeyError.
STATUS_NAMES: dict[str, str] = {
    "created": "Yaratilgan",
    "locked": "Bloklangan",
    "assigned": "Tayinlangan",
    "in_progress": "Bajarilmoqda",
    "blocked": "Toʻxtatilgan",
    "in_review": "Koʻrikda",
    "completed": "Yakunlangan",
    "cancelled": "Bekor qilingan",
    "archived": "Arxivlangan",
}

STATUS_ICONS: dict[str, str] = {
    "created": "🆕",
    "locked": "🔒",
    "assigned": "📥",
    "in_progress": "⚙️",
    "blocked": "⛔️",
    "in_review": "🔍",
    "completed": "✅",
    "cancelled": "🚫",
    "archived": "📦",
}

PRIORITY_BADGES: dict[str, str] = {
    "low": "🔵 Past",
    "medium": "🟢 Oʻrta",
    "high": "🟠 Yuqori",
    "critical": "🔴 Kritik",
}

TYPE_BADGES: dict[str, str] = {
    "simple": "📄 Oddiy",
    "urgent": "⚡️ Tezkor",
    "recurring": "🔁 Takroriy",
    "complex": "🧩 Murakkab",
}


def _value(enum_or_str: object) -> str:
    """Enum members and bare strings both reach here from ORM columns."""
    return str(getattr(enum_or_str, "value", enum_or_str) or "")


def status_label(status: object) -> str:
    key = _value(status)
    return f"{STATUS_ICONS.get(key, '•')} {STATUS_NAMES.get(key, key)}"


# ---------------------------------------------------------------------------
# Event headlines
# ---------------------------------------------------------------------------

#: event_type -> (icon, headline). The headline replaces the raw notification
#: title so every Telegram card opens with a consistent, scannable banner. An
#: event missing from this table falls back to its own title, which is why a
#: newly added domain event still renders sensibly without a code change here.
EVENT_HEADLINES: dict[str, tuple[str, str]] = {
    "task.assigned": ("🎯", "Yangi topshiriq"),
    "task.status_changed": ("🔄", "Holat oʻzgardi"),
    "task.completed": ("✅", "Topshiriq yakunlandi"),
    "task.cancelled": ("🚫", "Topshiriq bekor qilindi"),
    "task.deadline_48h": ("🗓", "Muddatga 48 soat"),
    "task.deadline_24h": ("⏳", "Muddatga 24 soat"),
    "task.deadline_2h": ("⏰", "Muddatga 2 soat"),
    "task.deadline_1h": ("🔔", "Muddatga 1 soat"),
    "task.deadline_30m": ("🚨", "Muddatga 30 daqiqa"),
    "task.deadline_missed": ("🔴", "Muddat oʻtkazildi"),
    "task.overdue_digest": ("🔴", "Muddati oʻtgan topshiriqlar"),
    "task.at_risk_unstarted": ("⚠️", "Xavf ostida"),
    "task.estimate_exceeds_deadline": ("📉", "Reja muddatga sigʻmaydi"),
    "task.review_requested": ("📝", "Koʻrik soʻralmoqda"),
    "task.needs_review": ("🔍", "Koʻrik talab qilinadi"),
    "task.response_irrelevant": ("↩️", "Javob mos kelmadi"),
    "task.escalated": ("📢", "Eskalatsiya"),
    "task.reassignment_locked": ("🔒", "Qayta tayinlash bloklandi"),
    "task.dependent_cancelled": ("🔗", "Bogʻliq topshiriq bekor qilindi"),
    "task.auto_blocker": ("⛔️", "Avtomatik bloker"),
    "task.unlocked": ("🔓", "Blokdan chiqarildi"),
    "task.response_created": ("💬", "Yangi javob"),
    "blocker.created": ("⛔️", "Yangi bloker"),
    "blocker.resolved": ("✅", "Bloker hal qilindi"),
    "deadline_request.submitted": ("🕰", "Muddat oʻzgartirish soʻrovi"),
    "deadline_request.decided": ("⚖️", "Muddat soʻroviga qaror"),
    "comment.created": ("💬", "Yangi izoh"),
    "dashboard.item_due": ("📊", "Dashboard maʼlumoti"),
    "report.ready": ("📊", "Hisobot tayyor"),
    "kpi.weekly": ("📈", "Haftalik natija"),
    "manual.broadcast": ("📣", "Eʼlon"),
    "score.changed": ("⭐️", "Ball oʻzgardi"),
}


def headline(event_type: str, title: str) -> str:
    icon, text = EVENT_HEADLINES.get(event_type, ("🔔", title))
    return f"{icon} <b>{esc(text)}</b>"


def notification_card(
    *,
    event_type: str,
    title: str,
    body: str,
    task=None,
    now: datetime | None = None,
) -> str:
    """The message a fanned-out notification becomes.

    Layout is banner → rule → task headline → detail lines → free body, so the
    first line is always the *why* and the second block is always the *what*.
    When the event carries no task the card degrades to banner + body, which is
    what non-task events (reports, broadcasts) get.
    """
    lines = [headline(event_type, title), RULE]

    if task is not None:
        lines.append(f"📌 <b>{esc(clip(task.title, 120))}</b>")
        meta = [status_label(task.status)]
        priority = PRIORITY_BADGES.get(_value(getattr(task, "priority", None)))
        if priority:
            meta.append(priority)
        type_badge = TYPE_BADGES.get(_value(getattr(task, "type", None)))
        if type_badge:
            meta.append(type_badge)
        lines.append(" · ".join(esc(m) for m in meta))
        dl = deadline_line(getattr(task, "deadline", None), now)
        if dl:
            lines.append(dl)
    elif title and event_type in EVENT_HEADLINES:
        # The banner said what happened; the notification's own title is still
        # the only thing naming *what it happened to* when no task was loaded.
        # For an unlisted event the banner already is the title, so repeating
        # it here would print the same line twice.
        lines.append(f"📌 <b>{esc(clip(title, 120))}</b>")

    if body:
        lines.append("")
        lines.append(esc(clip(body, 700)))

    return fit("\n".join(lines))


def task_card(task, now: datetime | None = None) -> str:
    """Full task detail, shown when the user taps a task in the bot."""
    lines = [
        f"📌 <b>{esc(clip(task.title, 200))}</b>",
        RULE,
        f"<b>Holat:</b> {esc(status_label(task.status))}",
    ]

    priority = PRIORITY_BADGES.get(_value(getattr(task, "priority", None)))
    if priority:
        lines.append(f"<b>Ustuvorlik:</b> {esc(priority)}")
    type_badge = TYPE_BADGES.get(_value(getattr(task, "type", None)))
    if type_badge:
        lines.append(f"<b>Turi:</b> {esc(type_badge)}")

    dl = deadline_line(getattr(task, "deadline", None), now)
    if dl:
        lines.append(dl)

    creator = getattr(task, "creator", None)
    if creator is not None:
        lines.append(f"👤 <b>Topshiriq beruvchi:</b> {esc(creator.full_name)}")

    if getattr(task, "description", None):
        lines.append("")
        lines.append(esc(clip(task.description, 900)))

    return fit("\n".join(lines))


def task_row(task, index: int, now: datetime | None = None) -> str:
    """One line in the task list — icon, number, title, time left."""
    icon = STATUS_ICONS.get(_value(task.status), "•")
    left = ""
    if getattr(task, "deadline", None) is not None:
        left = f" · {humanize_left(task.deadline, now)}"
    return f"{icon} <b>{index}.</b> {esc(clip(task.title, 60))}{esc(left)}"


#: Keyed by `DashboardPeriod.value` — the cadence as a list-row suffix.
DASHBOARD_PERIOD_NAMES: dict[str, str] = {
    "daily": "har kuni",
    "weekly": "har hafta",
    "monthly": "har oy",
    "quarterly": "har chorak",
}


def dashboard_row(
    item, cycle_end: datetime | None, index: int, now: datetime | None = None
) -> str:
    """One line in the "Topshiriqlarim" dashboard-files section.

    Numbered in the same sequence as the task rows above it: to the user this
    is one list of things owed, not two, even though the two halves come from
    unrelated tables and only the task half is tappable.
    """
    cadence = DASHBOARD_PERIOD_NAMES.get(_value(getattr(item, "period", None)), "")
    meta = [part for part in (cadence, humanize_left(cycle_end, now) if cycle_end else "") if part]
    tail = f" · {' · '.join(meta)}" if meta else ""
    return f"📊 <b>{index}.</b> {esc(clip(item.title, 60))}{esc(tail)}"
