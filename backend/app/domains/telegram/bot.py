"""Telegram long-poll bot worker (samaradorlik-47k.3 / TG-3, extended by 0z6).

Phase 1 scope: account linking only. No public URL — the worker calls
`getUpdates` in a loop, so no webhook or inbound port is required.

Phase 2 (epic samaradorlik-0z6) makes the same worker a task surface: voice
messages become tasks, and inline buttons drive status moves, response
submission and review decisions. Every one of those actions resolves the
Telegram sender to a platform user and calls the existing backend handler as
that user (see `actions`), so RBAC and task rules are never re-implemented
here.

Phase 3 turns it into a full client: a persistent inline menu, a paginated task
list, and a three-step task-creation draft — plus a Mini App button that opens
the real web UI inside Telegram. The rule from phase 2 is unchanged: the bot
translates taps into calls on `tasks_api`, and owns no task logic of its own.

All handshake logic lives in `service`; all presentation lives in `format` and
`keyboards`; this module only routes updates and holds the per-chat state a
chat conversation needs.

Update flow:
    /start          -> linked users get the menu, unlinked get the link prompt
    /start <token>  -> resolve_token -> reply asking for the contact, with a
                       one-tap `request_contact` keyboard.
    contact message -> verify_and_bind(token, tg_user_id, shared_phone)
    callback_query  -> `handle_callback`
    voice / files   -> task creation & response submission

The pending token and every conversation step are held per Telegram chat in
memory. That state is intentionally ephemeral: on restart the user simply taps
the button again, and the token itself is still validated server-side.
"""
from __future__ import annotations

import asyncio
import logging
import uuid

import httpx

import app.shared.db.registry  # noqa: F401  — configure all ORM mappers
from app.domains.tasks import api as tasks_api
from app.domains.tasks.models import TaskFile, TaskStatus
from app.domains.telegram import actions, format as fmt, keyboards, service, task_create, voice_tasks
from app.domains.telegram.identity import NotLinked, find_telegram_user, resolve_telegram_user
from app.domains.telegram.keyboards import (
    CB_APPROVE,
    CB_CANCEL,
    CB_LIST,
    CB_MENU,
    CB_NEW,
    CB_PICK,
    CB_REJECT,
    CB_RESPOND,
    CB_STATUS,
    CB_VIEW,
    STATUS_LABELS,
    build_task_keyboard,
)
from app.domains.telegram.task_create import Draft, STEP_ASSIGNEE, STEP_DEADLINE, STEP_TITLE
from app.shared.core.config import settings
from app.shared.db.session import AsyncSessionLocal
from app.shared.storage import put_object

logger = logging.getLogger(__name__)

API_BASE = "https://api.telegram.org"

#: Tasks per page in the bot's task list. Five keeps the numbered button row to
#: a single line and the message body scannable without scrolling.
PAGE_SIZE = 5

#: chat_id -> token awaiting a contact share.
_pending: dict[int, str] = {}

#: chat_id -> task the user is composing a response for (phase 2). Ephemeral
#: like `_pending`: after a restart the user taps the button again.
_awaiting_response: dict[int, uuid.UUID] = {}

#: chat_id -> task awaiting a typed rejection reason (the backend requires one).
_awaiting_reject: dict[int, uuid.UUID] = {}

#: chat_id -> in-flight new-task draft (phase 3).
_drafts: dict[int, Draft] = {}


def _reset_chat(chat_id: int) -> None:
    """Drop every conversation state for a chat.

    Called whenever a new flow starts, so a half-finished draft or an armed
    "type your response" prompt cannot swallow the next unrelated message —
    that silent capture was the single most confusing bot behaviour to debug.
    """
    _awaiting_response.pop(chat_id, None)
    _awaiting_reject.pop(chat_id, None)
    _drafts.pop(chat_id, None)


# ---- user-facing copy (Uzbek latin, matching the product language) ---------

MSG_ASK_CONTACT = (
    "Hisobingizni bogʻlash uchun telefon raqamingizni ulashing.\n"
    "Quyidagi «📱 Raqamni ulashish» tugmasini bosing."
)
MSG_NO_TOKEN = (
    "👋 <b>Assalomu alaykum!</b>\n"
    "Bu — <b>Kotibiyat</b> topshiriqlar boshqaruvi boti.\n\n"
    "Hisobingiz hali bogʻlanmagan. Tizimga kiring va "
    "«Telegramni bogʻlash» sahifasidagi havolani oching."
)
MSG_INVALID = "❌ Havola notoʻgʻri. Iltimos, tizimdan yangi havola oling."
MSG_EXPIRED = "⌛️ Havola muddati tugagan. Iltimos, tizimdan yangi havola oling."
MSG_USED = "♻️ Bu havola allaqachon ishlatilgan. Yangi havola oling."
MSG_MISMATCH = (
    "⚠️ Ulashilgan raqam tizimga kiritgan raqamingizga mos kelmadi.\n"
    "Iltimos, toʻgʻri raqamni ulashing."
)
MSG_ALREADY_LINKED = "🔒 Bu Telegram hisobi boshqa foydalanuvchiga bogʻlangan."
#: Havola kuygan/ishlatilgan, lekin hisob allaqachon bogʻlangan — bu xato emas.
MSG_ALREADY_OK = "✅ <b>Hisobingiz allaqachon bogʻlangan.</b> Hammasi joyida."
MSG_LINKED = "✅ <b>Telegram hisobingiz muvaffaqiyatli bogʻlandi.</b>"
MSG_CONTACT_NOT_OWN = "Iltimos, oʻzingizning kontaktingizni ulashing."
MSG_ERROR = "Kutilmagan xatolik. Keyinroq qayta urinib koʻring."

# ---- phase 2 copy (samaradorlik-0z6) ---------------------------------------

MSG_NOT_LINKED = (
    "Hisobingiz bogʻlanmagan.\n"
    "Tizimdagi «Telegramni bogʻlash» sahifasidan havolani oching."
)
MSG_TASK_NOT_FOUND = "Topshiriq topilmadi."
MSG_STALE_CALLBACK = "Bu amal endi mavjud emas — topshiriq holati oʻzgargan."
MSG_VOICE_FORBIDDEN = "Sizda ovoz orqali topshiriq yaratish huquqi yoʻq."
MSG_VOICE_ACCEPTED = "🎧 Ovozli xabar qabul qilindi, topshiriqlar tayyorlanmoqda…"
MSG_VOICE_FAILED = "Ovozli xabarni qayta ishlashda xatolik."
MSG_FILE_TOO_BIG = "Fayl juda katta (maksimum 20 MB)."
MSG_FILE_FAILED = "Faylni yuklab boʻlmadi."
MSG_RESPONSE_SENT = "✅ Javobingiz yuborildi."
MSG_ASK_RESPONSE = "Javob matnini yozing yoki fayl yuboring."
MSG_ASK_REJECT_REASON = "Rad etish sababini yozing (kamida 3 belgi)."
MSG_APPROVED = "✅ Topshiriq tasdiqlandi."
MSG_REJECTED = "↩️ Topshiriq qayta ishlashga qaytarildi."

# ---- phase 3 copy (menu, list, creation) -----------------------------------

MSG_MENU = (
    "🏠 <b>Kotibiyat</b>\n"
    f"{fmt.RULE}\n"
    "Quyidagi tugmalardan birini tanlang."
)
MSG_NO_TASKS = "📭 Sizda faol topshiriqlar yoʻq."
MSG_LIST_HEADER = "📋 <b>Topshiriqlarim</b>"
MSG_DASHBOARD_HEADER = "📊 <b>Hisobotlar tahlili</b>"
MSG_CANCELLED = "✖️ Bekor qilindi."
MSG_NEW_ASK_TITLE = (
    "➕ <b>Yangi topshiriq</b>\n"
    f"{fmt.RULE}\n"
    "1/3 — Topshiriq <b>nomini</b> yozing."
)
MSG_NEW_ASK_ASSIGNEE = "2/3 — <b>Ijrochini</b> tanlang."
MSG_NEW_ASK_DEADLINE = "3/3 — <b>Muddatni</b> tanlang."
MSG_NEW_TITLE_TOO_SHORT = "Nom juda qisqa — kamida 3 belgi yozing."
MSG_NEW_NO_MEMBERS = "Sizga biriktirilgan ijrochilar yoʻq — topshiriq belgilab boʻlmaydi."
MSG_NEW_FORBIDDEN = "Sizda topshiriq yaratish huquqi yoʻq."
MSG_NEW_CREATED = "🎉 <b>Topshiriq yaratildi!</b>"
MSG_DRAFT_LOST = "Qoralama topilmadi. Menyudan qaytadan boshlang."

#: Commands registered with Telegram, so the "/" menu in the chat is populated
#: instead of showing "no commands".
BOT_COMMANDS = [
    {"command": "start", "description": "Botni ishga tushirish"},
    {"command": "menu", "description": "Asosiy menyu"},
    {"command": "tasks", "description": "Topshiriqlarim"},
    {"command": "new", "description": "Yangi topshiriq"},
    {"command": "help", "description": "Yordam"},
]

MSG_HELP = (
    "ℹ️ <b>Yordam</b>\n"
    f"{fmt.RULE}\n"
    "/menu — asosiy menyu\n"
    "/tasks — topshiriqlaringiz roʻyxati\n"
    "/new — yangi topshiriq yaratish\n\n"
    "🎤 Ovozli xabar yuborsangiz, undan avtomatik topshiriqlar tayyorlanadi "
    "(ruxsat mavjud boʻlsa).\n"
    "🌐 Toʻliq imkoniyatlar uchun «Tizimni ochish» tugmasini bosing."
)

#: Retained for compatibility with `format.STATUS_NAMES`, which is now the
#: single source. Keyed by TaskStatus so existing callers keep working.
STATUS_NAMES: dict[TaskStatus, str] = {
    status: fmt.STATUS_NAMES.get(status.value, status.value) for status in TaskStatus
}

_CONTACT_KEYBOARD = {
    "keyboard": [[{"text": "📱 Raqamni ulashish", "request_contact": True}]],
    "resize_keyboard": True,
    "one_time_keyboard": True,
}

# ---- callback payloads -----------------------------------------------------
# Encoding and keyboard construction live in `keyboards`; these aliases keep
# the historical `bot._cb` / `bot._parse_cb` entry points working.

_cb = keyboards.cb
_parse_cb = keyboards.parse_cb
_nav = keyboards.nav


class TelegramClient:
    """Thin async wrapper over the Bot API methods this worker needs."""

    def __init__(self, token: str, timeout: int | None = None) -> None:
        self._token = token
        self._base = f"{API_BASE}/bot{token}"
        self._poll_timeout = timeout or settings.TELEGRAM_POLL_TIMEOUT
        # Read timeout must exceed the long-poll window or every poll aborts.
        self._client = httpx.AsyncClient(timeout=self._poll_timeout + 15)

    async def get_updates(self, offset: int | None = None) -> list[dict]:
        params: dict[str, object] = {"timeout": self._poll_timeout}
        if offset is not None:
            params["offset"] = offset
        r = await self._client.get(f"{self._base}/getUpdates", params=params)
        r.raise_for_status()
        return r.json().get("result", [])

    async def send_message(
        self, chat_id: int, text: str, reply_markup: dict | None = None
    ) -> None:
        payload: dict[str, object] = {
            "chat_id": chat_id,
            "text": text,
            # Every outbound string is built by `format`, which escapes the
            # three HTML entities. HTML rather than Markdown because a task
            # title containing `_` or `*` would otherwise 400 the whole send.
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        else:
            # Drop the contact keyboard once the handshake is over.
            payload["reply_markup"] = {"remove_keyboard": True}

        r = await self._client.post(f"{self._base}/sendMessage", json=payload)
        if r.status_code == 400:
            # Same fallback as the notification sender: an unparseable entity
            # must cost the formatting, not the whole reply.
            logger.warning("telegram HTML reply rejected, retrying as plain text")
            payload.pop("parse_mode", None)
            payload["text"] = fmt.strip_html(text)
            r = await self._client.post(f"{self._base}/sendMessage", json=payload)
        r.raise_for_status()

    async def answer_callback_query(
        self, callback_id: str, text: str | None = None
    ) -> None:
        """Clear the button's spinner.

        Telegram keeps the inline button in a loading state until this is
        called, so it runs on every callback path including failures.
        """
        payload: dict[str, object] = {"callback_query_id": callback_id}
        if text:
            # The toast caps at 200 chars; longer detail goes out as a message.
            payload["text"] = text[:200]
        r = await self._client.post(f"{self._base}/answerCallbackQuery", json=payload)
        r.raise_for_status()

    async def get_file_path(self, file_id: str) -> str | None:
        """Resolve a file_id to the relative path used by the download URL."""
        r = await self._client.get(f"{self._base}/getFile", params={"file_id": file_id})
        r.raise_for_status()
        return (r.json().get("result") or {}).get("file_path")

    async def download_file(self, file_path: str) -> bytes:
        """Fetch file bytes. Bot API caps downloads at 20 MB."""
        r = await self._client.get(f"{API_BASE}/file/bot{self._token}/{file_path}")
        r.raise_for_status()
        return r.content

    async def set_my_commands(self, commands: list[dict]) -> None:
        r = await self._client.post(
            f"{self._base}/setMyCommands", json={"commands": commands}
        )
        r.raise_for_status()

    async def set_chat_menu_button(self, menu_button: dict) -> None:
        """Set the global (no chat_id) menu button — the ☰ next to the input."""
        r = await self._client.post(
            f"{self._base}/setChatMenuButton", json={"menu_button": menu_button}
        )
        r.raise_for_status()

    async def aclose(self) -> None:
        await self._client.aclose()


def _mask_phone(phone: str | None) -> str | None:
    """`+998901234567` -> `+998 90 *** ** 67` — eslatishga yetadi, oshkor qilmaydi."""
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) != 12:
        return None
    return f"+{digits[:3]} {digits[3:5]} *** ** {digits[10:]}"


def _mismatch_text(expected: str | None) -> str:
    """Mos kelmagan raqam haqidagi javob — qaysi raqam kutilganini ham aytadi."""
    masked = _mask_phone(expected)
    if masked is None:
        return MSG_MISMATCH
    return f"{MSG_MISMATCH}\nTizimda kiritgan raqamingiz: <b>{masked}</b>"


def _extract_token(text: str) -> str | None:
    """Pull the nonce out of `/start <token>` (Telegram sends it as one arg)."""
    parts = (text or "").strip().split(maxsplit=1)
    if not parts or not parts[0].startswith("/start"):
        return None
    return parts[1].strip() if len(parts) > 1 and parts[1].strip() else None


# ---------------------------------------------------------------------------
# Menu
# ---------------------------------------------------------------------------


async def send_menu(client: TelegramClient, chat_id: int, user, db) -> None:
    """Render the home screen for an already-resolved user."""
    can_create = False
    try:
        can_create = await task_create.can_create(db, user)
    except Exception:  # noqa: BLE001 — a permission-cache outage must not hide the menu
        logger.warning("task_create permission check failed", exc_info=True)
    greeting = (
        f"👋 <b>{fmt.esc(user.full_name)}</b>\n{MSG_MENU}"
        if getattr(user, "full_name", None)
        else MSG_MENU
    )
    await client.send_message(
        chat_id, greeting, keyboards.main_menu(can_create=can_create)
    )


async def handle_menu(client: TelegramClient, chat_id: int, from_user_id: int) -> None:
    """`/menu` and the 🏠 button. Unlinked users get the link prompt instead."""
    _reset_chat(chat_id)
    async with AsyncSessionLocal() as db:
        user = await find_telegram_user(db, int(from_user_id))
        if user is None:
            await client.send_message(chat_id, MSG_NOT_LINKED)
            return
        await send_menu(client, chat_id, user, db)


async def handle_start(client: TelegramClient, chat_id: int, text: str, from_user_id: int) -> None:
    """`/start`, with or without a linking token.

    A bare `/start` from a *linked* account is the common case — the user
    reopened the chat, or tapped "Start" after a notification — and must show
    the menu. Answering it with "your account is not linked" was the bot's most
    reported bug: the reply was chosen from the absence of a deeplink token,
    which says nothing about whether the account is linked.
    """
    token = _extract_token(text)
    if token is None:
        _reset_chat(chat_id)
        async with AsyncSessionLocal() as db:
            user = await find_telegram_user(db, int(from_user_id))
            if user is not None:
                await send_menu(client, chat_id, user, db)
                return
        await client.send_message(chat_id, MSG_NO_TOKEN)
        return

    async with AsyncSessionLocal() as db:
        try:
            await service.resolve_token(db, token)
        except service.LinkError as exc:
            # Havola ishlamadi. Lekin bu hisob allaqachon bogʻlangan boʻlishi
            # mumkin — eng koʻp uchraydigan holat: foydalanuvchi havolani ikki
            # marta bosdi yoki bogʻlangandan keyin eski havolani qayta ochdi.
            # Bunda xato koʻrsatish «bogʻlanmadi» degan taassurot qoldiradi,
            # holbuki hammasi joyida. Shuning uchun avval haqiqiy holatni
            # tekshiramiz.
            user = await find_telegram_user(db, int(from_user_id))
            if user is not None:
                await client.send_message(chat_id, MSG_ALREADY_OK)
                await send_menu(client, chat_id, user, db)
                return
            if isinstance(exc, service.TokenExpired):
                await client.send_message(chat_id, MSG_EXPIRED)
            elif isinstance(exc, service.TokenAlreadyUsed):
                await client.send_message(chat_id, MSG_USED)
            else:
                await client.send_message(chat_id, MSG_INVALID)
            return

    _pending[chat_id] = token
    await client.send_message(chat_id, MSG_ASK_CONTACT, reply_markup=_CONTACT_KEYBOARD)


async def handle_contact(
    client: TelegramClient, chat_id: int, contact: dict, from_user_id: int
) -> None:
    # A user can forward someone else's contact card; only their own proves
    # ownership of the number.
    contact_user_id = contact.get("user_id")
    if contact_user_id is not None and int(contact_user_id) != int(from_user_id):
        await client.send_message(chat_id, MSG_CONTACT_NOT_OWN)
        return

    phone = contact.get("phone_number") or ""

    async with AsyncSessionLocal() as db:
        # Nomzod tokenlar, tartib bilan:
        #   1. shu chatning xotiradagi tokeni — odatdagi tez yoʻl;
        #   2. ulashilgan raqam boʻyicha topilgan TIRIK havola.
        #
        # Ikkinchisi ikkita haqiqiy nosozlikni yopadi: (a) bot qayta ishga
        # tushgan yoki boshqa nusxa `/start` ni koʻrgan — xotira boʻsh, va
        # foydalanuvchi toʻgʻri havola bilan ham «bogʻlanmagan» javobini
        # olardi; (b) xotiradagi token eskirgan (foydalanuvchi tizimdan yangi
        # havola olib, eski chatdagi kontaktni yuborgan) — «muddat tugagan»
        # xatosi chiqardi, holbuki tirik havola bor edi.
        #
        # Xavfsizlik oʻzgarmaydi: raqam yuboruvchining oʻziniki ekani yuqorida
        # tekshirilgan, `find_pending_by_phone` esa faqat AYNAN oʻsha raqamga
        # olingan kutayotgan havolani qaytaradi.
        candidates: list[str] = []
        cached = _pending.get(chat_id)
        if cached:
            candidates.append(cached)
        fresh = await service.find_pending_by_phone(db, phone)
        if fresh is not None and fresh.token not in candidates:
            candidates.append(fresh.token)

        if not candidates:
            await client.send_message(chat_id, MSG_NO_TOKEN)
            return

        failure: service.LinkError | None = None
        for candidate in candidates:
            try:
                await service.verify_and_bind(db, candidate, int(from_user_id), phone)
                failure = None
                break
            except service.AlreadyLinked as exc:
                # Bu Telegram hisobi boshqa odamniki — boshqa token ham
                # yordam bermaydi.
                failure = exc
                break
            except service.LinkError as exc:
                failure = exc
                continue

        if failure is not None:
            if isinstance(failure, service.PhoneMismatch):
                # Havola PENDING boʻlib qoladi — foydalanuvchi yangi havolasiz
                # qayta urinib koʻra oladi.
                await client.send_message(
                    chat_id, _mismatch_text(failure.expected), reply_markup=_CONTACT_KEYBOARD
                )
                return
            _pending.pop(chat_id, None)
            if isinstance(failure, service.AlreadyLinked):
                await client.send_message(chat_id, MSG_ALREADY_LINKED)
            elif isinstance(failure, service.TokenExpired):
                await client.send_message(chat_id, MSG_EXPIRED)
            elif isinstance(failure, service.TokenAlreadyUsed):
                await client.send_message(chat_id, MSG_USED)
            else:
                await client.send_message(chat_id, MSG_INVALID)
            return

        _pending.pop(chat_id, None)
        await client.send_message(chat_id, MSG_LINKED)
        # Straight into the menu — a freshly linked user with no next step is
        # the same dead end the bare `/start` used to produce.
        user = await find_telegram_user(db, int(from_user_id))
        if user is not None:
            await send_menu(client, chat_id, user, db)


# ---------------------------------------------------------------------------
# Task list
# ---------------------------------------------------------------------------


async def _fetch_tasks(db, user, page: int) -> tuple[list, bool]:
    """One page of the caller's tasks, plus whether another page follows.

    Delegates to `tasks_api.list_tasks` rather than querying `Task` directly,
    so the bot inherits its `scope="mine"` visibility rule verbatim. Every
    `Query(...)`-defaulted parameter is passed explicitly: called outside
    FastAPI those defaults are `Query` objects, not `None`, and would be
    spliced into the WHERE clause as filters.
    """
    result = await tasks_api.list_tasks(
        status_filter=None,
        priority_filter=None,
        type_filter=None,
        department_id=None,
        assignee_id=None,
        search=None,
        deadline_from=None,
        deadline_to=None,
        needs_review=None,
        scope="mine",
        page=page + 1,
        page_size=PAGE_SIZE,
        db=db,
        current_user=user,
    )
    items = result.get("items", [])
    total = result.get("total") or 0
    return items, (page + 1) * PAGE_SIZE < total


async def _fetch_dashboard_items(db, user) -> list[tuple]:
    """(item, cycle_end) pairs this user still owes an approved summary for.

    Shown only on the first page: the list paginates over tasks, and repeating
    the same handful of items under every page would read as duplicates.
    """
    from app.domains.dashboard_files import service as dashboard_service

    items = await dashboard_service.pending_items_for(db, user.id)
    return [
        (item, dashboard_service.next_cycle_start(item.period)) for item in items
    ]


async def handle_list(
    client: TelegramClient, chat_id: int, from_user_id: int, page: int
) -> None:
    _reset_chat(chat_id)
    async with AsyncSessionLocal() as db:
        user = await find_telegram_user(db, int(from_user_id))
        if user is None:
            await client.send_message(chat_id, MSG_NOT_LINKED)
            return

        tasks, has_next = await _fetch_tasks(db, user, page)
        dashboard = await _fetch_dashboard_items(db, user) if page == 0 else []
        if not tasks and not dashboard:
            await client.send_message(chat_id, MSG_NO_TASKS, keyboards.back_to_menu())
            return

        lines = [MSG_LIST_HEADER, fmt.RULE]
        offset = page * PAGE_SIZE
        lines += [fmt.task_row(t, offset + i) for i, t in enumerate(tasks, start=1)]

        if dashboard:
            # Own sub-header: these are answered by uploading a sheet in the
            # Mini App, not by the numbered buttons under the task rows.
            lines += ["", MSG_DASHBOARD_HEADER]
            start = offset + len(tasks) + 1
            lines += [
                fmt.dashboard_row(item, cycle_end, start + i)
                for i, (item, cycle_end) in enumerate(dashboard)
            ]

        await client.send_message(
            chat_id,
            fmt.fit("\n".join(lines)),
            keyboards.task_list_keyboard(
                tasks, page, has_next, with_dashboard=bool(dashboard)
            ),
        )


# ---------------------------------------------------------------------------
# Task creation draft
# ---------------------------------------------------------------------------


async def handle_new_task(client: TelegramClient, chat_id: int, from_user_id: int) -> None:
    """Open a new draft, after checking the user may create tasks at all."""
    _reset_chat(chat_id)
    async with AsyncSessionLocal() as db:
        user = await find_telegram_user(db, int(from_user_id))
        if user is None:
            await client.send_message(chat_id, MSG_NOT_LINKED)
            return
        if not await task_create.can_create(db, user):
            await client.send_message(chat_id, MSG_NEW_FORBIDDEN, keyboards.back_to_menu())
            return

    _drafts[chat_id] = Draft(step=STEP_TITLE)
    await client.send_message(chat_id, MSG_NEW_ASK_TITLE, keyboards.cancel_only())


async def handle_draft_title(
    client: TelegramClient, chat_id: int, from_user_id: int, text: str
) -> None:
    draft = _drafts.get(chat_id)
    if draft is None:  # pragma: no cover — guarded by the caller
        return

    title = (text or "").strip()
    if len(title) < 3:
        # Keep the draft armed so the user just types a longer title.
        await client.send_message(chat_id, MSG_NEW_TITLE_TOO_SHORT, keyboards.cancel_only())
        return

    async with AsyncSessionLocal() as db:
        user = await find_telegram_user(db, int(from_user_id))
        if user is None:
            _drafts.pop(chat_id, None)
            await client.send_message(chat_id, MSG_NOT_LINKED)
            return
        members = await task_create.assignable(db, user)

    if not members:
        _drafts.pop(chat_id, None)
        await client.send_message(chat_id, MSG_NEW_NO_MEMBERS, keyboards.back_to_menu())
        return

    draft.title = title
    draft.members = [(m.id, m.full_name or m.username) for m in members]
    draft.step = STEP_ASSIGNEE

    lines = [MSG_NEW_ASK_ASSIGNEE, fmt.RULE, f"📌 {fmt.esc(fmt.clip(title, 120))}"]
    await client.send_message(
        chat_id, "\n".join(lines), keyboards.assignee_keyboard(members)
    )


async def _draft_pick(
    client: TelegramClient, chat_id: int, from_user_id: int, arg: str | None
) -> None:
    """Handle a numbered pick in whichever draft step is active."""
    draft = _drafts.get(chat_id)
    if draft is None or arg is None:
        await client.send_message(chat_id, MSG_DRAFT_LOST, keyboards.back_to_menu())
        return
    try:
        index = int(arg)
    except ValueError:
        await client.send_message(chat_id, MSG_DRAFT_LOST, keyboards.back_to_menu())
        return

    if draft.step == STEP_ASSIGNEE:
        if not 0 <= index < len(draft.members):
            await client.send_message(chat_id, MSG_DRAFT_LOST, keyboards.back_to_menu())
            return
        draft.assignee_id, name = draft.members[index]
        draft.step = STEP_DEADLINE
        lines = [
            MSG_NEW_ASK_DEADLINE,
            fmt.RULE,
            f"📌 {fmt.esc(fmt.clip(draft.title or '', 120))}",
            f"👤 {fmt.esc(name)}",
        ]
        await client.send_message(
            chat_id, "\n".join(lines), keyboards.deadline_keyboard()
        )
        return

    if draft.step == STEP_DEADLINE:
        # In this step the callback arg is a preset in hours, not a list index.
        if draft.title is None or draft.assignee_id is None:
            await client.send_message(chat_id, MSG_DRAFT_LOST, keyboards.back_to_menu())
            return
        deadline = task_create.deadline_from_hours(index)
        async with AsyncSessionLocal() as db:
            user = await find_telegram_user(db, int(from_user_id))
            if user is None:
                _drafts.pop(chat_id, None)
                await client.send_message(chat_id, MSG_NOT_LINKED)
                return
            try:
                task_id = await task_create.create(
                    db,
                    user=user,
                    title=draft.title,
                    assignee_id=draft.assignee_id,
                    deadline=deadline,
                )
            except actions.ActionError as exc:
                _drafts.pop(chat_id, None)
                await client.send_message(
                    chat_id, fmt.esc(exc.detail), keyboards.back_to_menu()
                )
                return

            _drafts.pop(chat_id, None)
            task = await actions.load_task(db, task_id)
            if task is None:  # pragma: no cover — just created
                await client.send_message(chat_id, MSG_NEW_CREATED, keyboards.back_to_menu())
                return
            await client.send_message(
                chat_id,
                f"{MSG_NEW_CREATED}\n{fmt.task_card(task)}",
                keyboards.build_task_keyboard(task),
            )
        return

    await client.send_message(chat_id, MSG_DRAFT_LOST, keyboards.back_to_menu())


# ---------------------------------------------------------------------------
# Phase 2 — task surface (samaradorlik-0z6)
# ---------------------------------------------------------------------------

#: Telegram's Bot API refuses to serve downloads above 20 MB, so a larger file
#: can never be fetched however it was sent — reject it with a reason instead
#: of failing mid-download.
MAX_TELEGRAM_FILE_BYTES = 20 * 1024 * 1024


def _declared_size(message: dict) -> int | None:
    """`file_size` Telegram advertises, so oversize files skip the download."""
    for key in ("document", "video", "audio", "voice"):
        item = message.get(key)
        if item and item.get("file_size") is not None:
            return int(item["file_size"])
    photos = message.get("photo") or []
    if photos and photos[-1].get("file_size") is not None:
        return int(photos[-1]["file_size"])
    return None


async def _store_attachment(
    db,
    *,
    user,
    task_id: uuid.UUID,
    data: bytes,
    filename: str,
    mime: str | None,
) -> uuid.UUID:
    """Persist one Telegram file as a TaskFile, mirroring the web upload route.

    Same MinIO key layout and same permission rule (`_can_upload_to_task`) as
    `POST /tasks/{id}/files`; only the byte source differs.
    """
    task = await actions.load_task(db, task_id)
    if task is None:
        raise actions.ActionError(404, MSG_TASK_NOT_FOUND)
    if not tasks_api._can_upload_to_task(task, user):
        raise actions.ActionError(
            403, "Faqat ijrochilar yoki topshiriq muallifi fayl biriktira oladi"
        )

    file_id = uuid.uuid4()
    safe_name = (filename or "file").replace("/", "_")[:255]
    key = f"tasks/{task_id}/{file_id}/{safe_name}"
    put_object(key, data, mime)

    db.add(
        TaskFile(
            id=file_id,
            task_id=task_id,
            user_id=user.id,
            minio_key=key,
            filename=safe_name,
            size_bytes=len(data),
            content_type=mime,
        )
    )
    await db.flush()
    return file_id


def render_task(task) -> str:
    """Task detail message body (delegates to the shared renderer)."""
    return fmt.task_card(task)


async def _send_task(client: TelegramClient, chat_id: int, task) -> None:
    await client.send_message(chat_id, render_task(task), build_task_keyboard(task))


async def handle_callback(client: TelegramClient, query: dict) -> None:
    """Route one inline-button press.

    The callback is answered on every path so the button never hangs, and all
    backend rejections surface as an explicit message rather than silence.
    """
    callback_id = query.get("id")
    message = query.get("message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    from_user_id = (query.get("from") or {}).get("id")
    parsed = _parse_cb(query.get("data") or "")

    async def _ack(text: str | None = None) -> None:
        if callback_id:
            try:
                await client.answer_callback_query(callback_id, text)
            except Exception:  # noqa: BLE001 — ack failure must not abort handling
                logger.warning("answerCallbackQuery failed", exc_info=True)

    if chat_id is None or from_user_id is None or parsed is None:
        await _ack()
        return

    verb, task_id, arg = parsed

    # Navigation verbs carry no task, so they are dispatched before the task
    # lookup that every task verb below depends on.
    if verb == CB_MENU:
        await _ack()
        await handle_menu(client, chat_id, from_user_id)
        return
    if verb == CB_LIST:
        await _ack()
        try:
            page = max(0, int(arg or "0"))
        except ValueError:
            page = 0
        await handle_list(client, chat_id, from_user_id, page)
        return
    if verb == CB_NEW:
        await _ack()
        await handle_new_task(client, chat_id, from_user_id)
        return
    if verb == CB_CANCEL:
        _reset_chat(chat_id)
        await _ack()
        await client.send_message(chat_id, MSG_CANCELLED, keyboards.back_to_menu())
        return
    if verb == CB_PICK:
        await _ack()
        await _draft_pick(client, chat_id, from_user_id, arg)
        return

    async with AsyncSessionLocal() as db:
        try:
            user = await resolve_telegram_user(db, int(from_user_id))
        except NotLinked:
            await _ack()
            await client.send_message(chat_id, MSG_NOT_LINKED)
            return

        task = await actions.load_task(db, task_id)
        if task is None:
            await _ack()
            await client.send_message(chat_id, MSG_TASK_NOT_FOUND)
            return

        if verb == CB_VIEW:
            await _ack()
            await _send_task(client, chat_id, task)
            return

        if verb == CB_STATUS:
            try:
                target = TaskStatus(arg)
            except ValueError:
                await _ack()
                await client.send_message(chat_id, MSG_STALE_CALLBACK)
                return
            # A button rendered before someone else moved the task would now be
            # an illegal transition; refresh instead of surfacing a raw 400.
            if target not in actions.allowed_status_targets(task):
                await _ack()
                await client.send_message(chat_id, MSG_STALE_CALLBACK)
                await _send_task(client, chat_id, task)
                return
            try:
                updated = await actions.move_status(
                    db, user=user, task_id=task_id, target=target
                )
            except actions.ActionError as exc:
                await _ack()
                await client.send_message(chat_id, fmt.esc(exc.detail))
                return
            await _ack()
            await _send_task(client, chat_id, updated)
            return

        if verb == CB_RESPOND:
            _reset_chat(chat_id)
            _awaiting_response[chat_id] = task_id
            await _ack()
            await client.send_message(chat_id, MSG_ASK_RESPONSE, keyboards.cancel_only())
            return

        if verb == CB_APPROVE:
            try:
                await actions.approve(db, user=user, task_id=task_id)
            except actions.ActionError as exc:
                await _ack()
                await client.send_message(chat_id, fmt.esc(exc.detail))
                return
            await _ack()
            await client.send_message(chat_id, MSG_APPROVED, keyboards.back_to_menu())
            return

        if verb == CB_REJECT:
            _reset_chat(chat_id)
            _awaiting_reject[chat_id] = task_id
            await _ack()
            await client.send_message(chat_id, MSG_ASK_REJECT_REASON, keyboards.cancel_only())
            return

    await _ack()


async def handle_reject_reason(
    client: TelegramClient, chat_id: int, from_user_id: int, text: str
) -> None:
    """Second half of the reject flow — the backend requires a reason.

    Approve is one tap; reject cannot be, so the task id is parked in
    `_awaiting_reject` and the next text message becomes the reason.
    """
    task_id = _awaiting_reject.get(chat_id)
    if task_id is None:  # pragma: no cover — guarded by the caller
        return

    reason = (text or "").strip()
    if len(reason) < 3:
        # Keep the chat armed so the user can simply type a longer reason.
        await client.send_message(chat_id, MSG_ASK_REJECT_REASON, keyboards.cancel_only())
        return

    _awaiting_reject.pop(chat_id, None)

    async with AsyncSessionLocal() as db:
        try:
            user = await resolve_telegram_user(db, int(from_user_id))
        except NotLinked:
            await client.send_message(chat_id, MSG_NOT_LINKED)
            return
        try:
            await actions.reject(db, user=user, task_id=task_id, reason=reason)
        except actions.ActionError as exc:
            await client.send_message(chat_id, fmt.esc(exc.detail))
            return

    await client.send_message(chat_id, MSG_REJECTED, keyboards.back_to_menu())


async def _download(client: TelegramClient, file_id: str) -> bytes | None:
    """Fetch one Telegram file, or None when it is unavailable/oversize."""
    path = await client.get_file_path(file_id)
    if not path:
        return None
    return await client.download_file(path)


def _message_file(message: dict) -> tuple[str, str, str | None] | None:
    """Pick the attachment to download: (file_id, filename, mime).

    Photos arrive as a size ladder; the last entry is the largest rendition.
    """
    doc = message.get("document")
    if doc and doc.get("file_id"):
        return doc["file_id"], doc.get("file_name") or "document", doc.get("mime_type")

    photos = message.get("photo") or []
    if photos:
        largest = photos[-1]
        return largest["file_id"], f"photo_{largest['file_id'][:8]}.jpg", "image/jpeg"

    for key, default_name in (("video", "video.mp4"), ("audio", "audio.mp3")):
        item = message.get(key)
        if item and item.get("file_id"):
            return (
                item["file_id"],
                item.get("file_name") or default_name,
                item.get("mime_type"),
            )
    return None


async def handle_response_message(
    client: TelegramClient, chat_id: int, from_user_id: int, message: dict
) -> None:
    """Submit a TaskResponse from chat text and/or one attachment.

    Files are uploaded through the same MinIO helper and TaskFile row shape the
    web upload endpoint uses, then handed to `create_task_response` as
    attachment ids — so relevance analysis (samaradorlik-6fo) runs unchanged.
    """
    task_id = _awaiting_response.get(chat_id)
    if task_id is None:  # pragma: no cover — guarded by the caller
        return

    comment = (message.get("text") or message.get("caption") or "").strip() or None
    file_info = _message_file(message)

    if comment is None and file_info is None:
        await client.send_message(chat_id, MSG_ASK_RESPONSE, keyboards.cancel_only())
        return

    async with AsyncSessionLocal() as db:
        try:
            user = await resolve_telegram_user(db, int(from_user_id))
        except NotLinked:
            await client.send_message(chat_id, MSG_NOT_LINKED)
            return

        attachment_ids: list[uuid.UUID] = []
        if file_info is not None:
            file_id, filename, mime = file_info
            size = _declared_size(message)
            if size is not None and size > MAX_TELEGRAM_FILE_BYTES:
                await client.send_message(chat_id, MSG_FILE_TOO_BIG)
                return
            try:
                data = await _download(client, file_id)
            except Exception:  # noqa: BLE001 — network/API failure
                logger.warning("telegram file download failed", exc_info=True)
                await client.send_message(chat_id, MSG_FILE_FAILED)
                return
            if not data:
                await client.send_message(chat_id, MSG_FILE_FAILED)
                return
            if len(data) > MAX_TELEGRAM_FILE_BYTES:
                await client.send_message(chat_id, MSG_FILE_TOO_BIG)
                return
            try:
                attachment_ids.append(
                    await _store_attachment(
                        db, user=user, task_id=task_id,
                        data=data, filename=filename, mime=mime,
                    )
                )
            except actions.ActionError as exc:
                await client.send_message(chat_id, fmt.esc(exc.detail))
                return

        try:
            await actions.submit_response(
                db,
                user=user,
                task_id=task_id,
                comment=comment,
                attachment_ids=attachment_ids,
            )
        except actions.ActionError as exc:
            await client.send_message(chat_id, fmt.esc(exc.detail))
            return

    _awaiting_response.pop(chat_id, None)
    await client.send_message(chat_id, MSG_RESPONSE_SENT, keyboards.back_to_menu())


async def handle_voice(
    client: TelegramClient, chat_id: int, from_user_id: int, message: dict
) -> None:
    """Voice message → real tasks through the Virtual Office pipeline.

    No STT or extraction logic lives here: the audio is handed to the same
    `virtual_office.service.run_audio` the web VO screen uses, behind the same
    VIRTUAL_OFFICE_MANAGE permission.
    """
    voice = message.get("voice") or message.get("audio") or {}
    file_id = voice.get("file_id")
    if not file_id:
        return

    size = voice.get("file_size")
    if size is not None and int(size) > MAX_TELEGRAM_FILE_BYTES:
        await client.send_message(chat_id, MSG_FILE_TOO_BIG)
        return

    async with AsyncSessionLocal() as db:
        try:
            user = await resolve_telegram_user(db, int(from_user_id))
        except NotLinked:
            await client.send_message(chat_id, MSG_NOT_LINKED)
            return

        if not await voice_tasks.can_create_tasks(db, user):
            await client.send_message(chat_id, MSG_VOICE_FORBIDDEN)
            return

        try:
            data = await _download(client, file_id)
        except Exception:  # noqa: BLE001 — network/API failure
            logger.warning("telegram voice download failed", exc_info=True)
            await client.send_message(chat_id, MSG_FILE_FAILED)
            return
        if not data:
            await client.send_message(chat_id, MSG_FILE_FAILED)
            return

        mime = voice.get("mime_type") or "audio/ogg"
        try:
            await voice_tasks.start_session(db, user=user, audio=data, mime=mime)
        except voice_tasks.VoiceError as exc:
            await client.send_message(chat_id, fmt.esc(str(exc)))
            return
        except Exception:  # noqa: BLE001 — pipeline kickoff failure
            logger.exception("telegram voice session failed")
            await client.send_message(chat_id, MSG_VOICE_FAILED)
            return

    await client.send_message(chat_id, MSG_VOICE_ACCEPTED)


async def handle_update(client: TelegramClient, update: dict) -> None:
    callback = update.get("callback_query")
    if callback:
        await handle_callback(client, callback)
        return

    message = update.get("message") or update.get("edited_message")
    if not message:
        return

    chat_id = (message.get("chat") or {}).get("id")
    from_user_id = (message.get("from") or {}).get("id")
    if chat_id is None or from_user_id is None:
        return

    if message.get("contact"):
        await handle_contact(client, chat_id, message["contact"], from_user_id)
        return

    text = message.get("text") or ""
    # `/cmd@botname` is what Telegram delivers in groups; split it off so the
    # command still matches.
    command = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""

    if command == "/start":
        await handle_start(client, chat_id, text, from_user_id)
        return

    # Linking always wins: a half-finished handshake must not be hijacked by a
    # later flow, and the contact step is the only way out of `_pending`.
    if chat_id in _pending:
        await client.send_message(chat_id, MSG_ASK_CONTACT, reply_markup=_CONTACT_KEYBOARD)
        return

    if command in ("/menu", "/help"):
        if command == "/help":
            await client.send_message(chat_id, MSG_HELP, keyboards.back_to_menu())
            return
        await handle_menu(client, chat_id, from_user_id)
        return
    if command == "/tasks":
        await handle_list(client, chat_id, from_user_id, 0)
        return
    if command == "/new":
        await handle_new_task(client, chat_id, from_user_id)
        return

    if chat_id in _awaiting_reject:
        await handle_reject_reason(client, chat_id, from_user_id, text)
        return

    if chat_id in _drafts and _drafts[chat_id].step == STEP_TITLE:
        await handle_draft_title(client, chat_id, from_user_id, text)
        return

    if message.get("voice") or message.get("audio"):
        await handle_voice(client, chat_id, from_user_id, message)
        return

    if chat_id in _awaiting_response:
        await handle_response_message(client, chat_id, from_user_id, message)
        return

    # Anything else from a linked user is treated as "show me what I can do".
    # Unlinked users get the onboarding text — note this is decided by an
    # actual lookup, never inferred from the absence of a deeplink token.
    async with AsyncSessionLocal() as db:
        user = await find_telegram_user(db, int(from_user_id))
        if user is not None:
            await send_menu(client, chat_id, user, db)
            return
    await client.send_message(chat_id, MSG_NO_TOKEN)


async def _configure(client: TelegramClient) -> None:
    """Publish the command list and the ☰ Mini App button.

    Both are global bot settings, so this runs once at startup and is
    best-effort: a failure here degrades the chrome, not the bot.
    """
    try:
        await client.set_my_commands(BOT_COMMANDS)
    except Exception:  # noqa: BLE001 — cosmetic
        logger.warning("setMyCommands failed", exc_info=True)

    url = keyboards.miniapp_url()
    if not url:
        return
    try:
        await client.set_chat_menu_button(
            {"type": "web_app", "text": "Kotibiyat", "web_app": {"url": url}}
        )
    except Exception:  # noqa: BLE001 — cosmetic
        logger.warning("setChatMenuButton failed", exc_info=True)


async def run_bot_loop() -> None:
    """Long-poll `getUpdates` forever, dispatching each update.

    A failing update must never kill the loop, so per-update errors are logged
    and skipped; transport errors back off briefly before the next poll.
    """
    if not settings.TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN is not set — bot worker cannot start")
        return

    client = TelegramClient(settings.TELEGRAM_BOT_TOKEN)
    offset: int | None = None
    logger.info("Telegram bot worker started (long-poll)")

    try:
        await _configure(client)
        while True:
            try:
                updates = await client.get_updates(offset)
            except Exception:
                logger.exception("getUpdates failed — retrying")
                await asyncio.sleep(5)
                continue

            for update in updates:
                # Advance past this update even if handling it raises, so a
                # poison message cannot wedge the loop forever.
                offset = update["update_id"] + 1
                try:
                    await handle_update(client, update)
                except Exception:
                    logger.exception("failed handling update %s", update.get("update_id"))
    finally:
        await client.aclose()
