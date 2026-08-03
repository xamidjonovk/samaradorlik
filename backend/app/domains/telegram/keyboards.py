"""Inline keyboards and callback encoding for the bot.

Everything the user can tap is built here so the notification fan-out and the
interactive bot offer the identical set of actions for a given task — the
fan-out previously had to reach into `bot` for its keyboard, which is what
forced `consumer` into a lazy import to dodge a cycle. This module imports only
models, so both sides can depend on it directly.

Two conventions worth keeping:

* **callback_data is budgeted.** Telegram caps it at 64 bytes, so payloads are
  `verb:task_hex[:arg]` rather than JSON. A bare `uuid.hex` is 32 chars, which
  leaves room for the verb and one short argument and nothing more.
* **Buttons reflect real state.** Status buttons come from `STATUS_TRANSITIONS`
  via `allowed_status_targets`, so a keyboard can never offer an illegal move;
  the backend still re-checks on press, since the message may be minutes old.
"""
from __future__ import annotations

import uuid

from app.domains.tasks.models import TaskStatus
from app.shared.core.config import settings

# ---- callback verbs --------------------------------------------------------

CB_VIEW = "v"
CB_STATUS = "s"
CB_RESPOND = "r"
CB_APPROVE = "a"
CB_REJECT = "x"
#: Menu / navigation verbs. These carry a page number or a selection id where a
#: task id would otherwise sit, so they use `_nav` rather than `cb`.
CB_MENU = "m"
CB_LIST = "l"
CB_NEW = "n"
CB_CANCEL = "c"
CB_PICK = "p"

#: A nil UUID stands in for "no task" so navigation callbacks share the single
#: `verb:hex[:arg]` grammar and one parser.
_NIL = uuid.UUID(int=0)


def cb(verb: str, task_id: uuid.UUID, arg: str | None = None) -> str:
    return f"{verb}:{task_id.hex}" + (f":{arg}" if arg else "")


def nav(verb: str, arg: str | None = None) -> str:
    return cb(verb, _NIL, arg)


def parse_cb(data: str) -> tuple[str, uuid.UUID, str | None] | None:
    """Decode `verb:task_hex[:arg]`; None when malformed."""
    parts = (data or "").split(":")
    if len(parts) < 2:
        return None
    try:
        task_id = uuid.UUID(hex=parts[1])
    except ValueError:
        return None
    return parts[0], task_id, parts[2] if len(parts) > 2 else None


# ---- Mini App --------------------------------------------------------------


def miniapp_url(path: str = "") -> str | None:
    """Absolute Mini App URL, or None when no public origin is configured."""
    base = (settings.TELEGRAM_MINIAPP_URL or "").rstrip("/")
    if not base.startswith("https://"):
        # Telegram silently refuses to open http:// or empty web_app URLs.
        return None
    return f"{base}/{path.lstrip('/')}" if path else base


def miniapp_button(text: str, path: str = "") -> dict | None:
    url = miniapp_url(path)
    return {"text": text, "web_app": {"url": url}} if url else None


# ---- keyboards -------------------------------------------------------------

#: Human labels for the status moves the bot offers as buttons.
STATUS_LABELS: dict[TaskStatus, str] = {
    TaskStatus.IN_PROGRESS: "▶️ Boshlash",
    TaskStatus.IN_REVIEW: "📤 Koʻrikka yuborish",
}


def build_task_keyboard(task, *, with_app: bool = True) -> dict | None:
    """Inline buttons for the actions currently legal on `task`.

    Review buttons appear only in IN_REVIEW; the reviewer permission itself is
    enforced by the backend when the button is pressed, not here — this only
    decides what is worth showing.
    """
    # Imported here rather than at module scope: `actions` pulls in the tasks
    # API, and importing that eagerly would cycle back through this module.
    from app.domains.telegram import actions

    rows: list[list[dict]] = []

    status_row = [
        {
            "text": STATUS_LABELS[target],
            "callback_data": cb(CB_STATUS, task.id, target.value),
        }
        for target in actions.allowed_status_targets(task)
        if target in STATUS_LABELS
    ]
    if status_row:
        rows.append(status_row)

    if task.status == TaskStatus.IN_PROGRESS:
        rows.append(
            [{"text": "💬 Javob yuborish", "callback_data": cb(CB_RESPOND, task.id)}]
        )

    if task.status == TaskStatus.IN_REVIEW:
        rows.append(
            [
                {"text": "✅ Tasdiqlash", "callback_data": cb(CB_APPROVE, task.id)},
                {"text": "↩️ Rad etish", "callback_data": cb(CB_REJECT, task.id)},
            ]
        )

    if with_app:
        app_button = miniapp_button("🌐 Ilovada ochish", f"/tasks/{task.id}")
        if app_button:
            rows.append([app_button])

    return {"inline_keyboard": rows} if rows else None


def main_menu(*, can_create: bool) -> dict:
    """The bot's home screen.

    `can_create` mirrors the backend's TASK_CREATE permission, so a XODIM never
    sees a button that would only answer "Permission denied" — the check is
    still repeated server-side when the flow runs.
    """
    rows: list[list[dict]] = [
        [
            {"text": "📋 Topshiriqlarim", "callback_data": nav(CB_LIST, "0")},
        ],
    ]
    if can_create:
        rows.append([{"text": "➕ Yangi topshiriq", "callback_data": nav(CB_NEW)}])

    app_button = miniapp_button("🚀 Tizimni ochish")
    if app_button:
        rows.append([app_button])

    return {"inline_keyboard": rows}


def task_list_keyboard(
    tasks, page: int, has_next: bool, *, with_dashboard: bool = False
) -> dict:
    """Numbered task buttons plus pagination.

    Numbers rather than titles: a Telegram inline button truncates at roughly
    30 characters, so a column of titles would render as a column of prefixes.
    The titles live in the message body, keyed by the same numbers.
    """
    rows: list[list[dict]] = []
    row: list[dict] = []
    for index, task in enumerate(tasks, start=1):
        row.append({"text": str(index), "callback_data": cb(CB_VIEW, task.id)})
        if len(row) == 5:
            rows.append(row)
            row = []
    if row:
        rows.append(row)

    pager: list[dict] = []
    if page > 0:
        pager.append({"text": "⬅️ Oldingi", "callback_data": nav(CB_LIST, str(page - 1))})
    if has_next:
        pager.append({"text": "Keyingi ➡️", "callback_data": nav(CB_LIST, str(page + 1))})
    if pager:
        rows.append(pager)

    if with_dashboard:
        # Dashboard items are answered by uploading a sheet, which no inline
        # button can do — the row is a Mini App link, not a callback.
        app_button = miniapp_button("📊 Hisobotlar tahlili", "/dashboard-files")
        if app_button:
            rows.append([app_button])

    rows.append([{"text": "🏠 Menyu", "callback_data": nav(CB_MENU)}])
    return {"inline_keyboard": rows}


def back_to_menu() -> dict:
    return {"inline_keyboard": [[{"text": "🏠 Menyu", "callback_data": nav(CB_MENU)}]]}


def cancel_only() -> dict:
    return {"inline_keyboard": [[{"text": "✖️ Bekor qilish", "callback_data": nav(CB_CANCEL)}]]}


def assignee_keyboard(members) -> dict:
    """One button per assignable member, plus a cancel row.

    `members` is the same list the web Virtual Office screen offers, so the bot
    can never propose an assignee the task-flow policy would reject.
    """
    rows = [
        [{"text": f"👤 {m.full_name}", "callback_data": nav(CB_PICK, str(index))}]
        for index, m in enumerate(members)
    ]
    rows.append([{"text": "✖️ Bekor qilish", "callback_data": nav(CB_CANCEL)}])
    return {"inline_keyboard": rows}


def deadline_keyboard() -> dict:
    """Preset deadlines — typing a date in chat is error-prone on mobile."""
    presets = [
        ("⚡️ 2 soat", "2"),
        ("🕓 4 soat", "4"),
        ("📅 Ertaga", "24"),
        ("🗓 3 kun", "72"),
        ("📆 1 hafta", "168"),
    ]
    rows: list[list[dict]] = []
    row: list[dict] = []
    for text, hours in presets:
        row.append({"text": text, "callback_data": nav(CB_PICK, hours)})
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([{"text": "✖️ Bekor qilish", "callback_data": nav(CB_CANCEL)}])
    return {"inline_keyboard": rows}
