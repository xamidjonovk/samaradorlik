"""Telegram long-poll bot worker (samaradorlik-47k.3 / TG-3, extended by 0z6).

Phase 1 scope: account linking only. No public URL — the worker calls
`getUpdates` in a loop, so no webhook or inbound port is required.

Phase 2 (epic samaradorlik-0z6) makes the same worker a task surface: voice
messages become tasks, and inline buttons drive status moves, response
submission and review decisions. Every one of those actions resolves the
Telegram sender to a platform user and calls the existing backend handler as
that user (see `actions`), so RBAC and task rules are never re-implemented
here.

All handshake logic lives in `service`; this module only translates Telegram
updates into service calls and service outcomes into user-facing replies.

Update flow:
    /start <token>  -> resolve_token -> reply asking for the contact, with a
                       one-tap `request_contact` keyboard.
    contact message -> verify_and_bind(token, tg_user_id, shared_phone)
    callback_query  -> `handle_callback` (phase 2)
    voice / files   -> task creation & response submission (phase 2)

The pending token is held per Telegram chat in memory between the two steps.
That state is intentionally ephemeral: on restart the user simply taps the
deeplink again, and the token itself is still validated server-side.
"""
from __future__ import annotations

import asyncio
import logging
import uuid

import httpx

import app.shared.db.registry  # noqa: F401  — configure all ORM mappers
from app.domains.tasks import api as tasks_api
from app.domains.tasks.models import TaskFile, TaskStatus
from app.domains.telegram import actions, service, voice_tasks
from app.domains.telegram.identity import NotLinked, resolve_telegram_user
from app.shared.core.config import settings
from app.shared.db.session import AsyncSessionLocal
from app.shared.storage import put_object

logger = logging.getLogger(__name__)

API_BASE = "https://api.telegram.org"

#: chat_id -> token awaiting a contact share.
_pending: dict[int, str] = {}

#: chat_id -> task the user is composing a response for (phase 2). Ephemeral
#: like `_pending`: after a restart the user taps the button again.
_awaiting_response: dict[int, uuid.UUID] = {}

#: chat_id -> task awaiting a typed rejection reason (the backend requires one).
_awaiting_reject: dict[int, uuid.UUID] = {}

# ---- user-facing copy (Uzbek latin, matching the product language) ---------

MSG_ASK_CONTACT = (
    "Hisobingizni bogʻlash uchun telefon raqamingizni ulashing.\n"
    "Quyidagi «📱 Raqamni ulashish» tugmasini bosing."
)
MSG_NO_TOKEN = (
    "Bogʻlash havolasi topilmadi.\n"
    "Iltimos, tizimdagi «Telegramni bogʻlash» sahifasidan havolani oching."
)
MSG_INVALID = "Havola notoʻgʻri. Iltimos, tizimdan yangi havola oling."
MSG_EXPIRED = "Havola muddati tugagan. Iltimos, tizimdan yangi havola oling."
MSG_USED = "Bu havola allaqachon ishlatilgan. Yangi havola oling."
MSG_MISMATCH = (
    "Ulashilgan raqam tizimga kiritgan raqamingizga mos kelmadi.\n"
    "Iltimos, toʻgʻri raqamni ulashing."
)
MSG_ALREADY_LINKED = "Bu Telegram hisobi boshqa foydalanuvchiga bogʻlangan."
MSG_LINKED = "✅ Telegram hisobingiz muvaffaqiyatli bogʻlandi."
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

#: Human labels for the status moves the bot offers as buttons.
STATUS_LABELS: dict[TaskStatus, str] = {
    TaskStatus.IN_PROGRESS: "▶️ Boshlash",
    TaskStatus.IN_REVIEW: "📤 Koʻrikka yuborish",
}

STATUS_NAMES: dict[TaskStatus, str] = {
    TaskStatus.CREATED: "Yaratilgan",
    TaskStatus.LOCKED: "Bloklangan",
    TaskStatus.ASSIGNED: "Tayinlangan",
    TaskStatus.IN_PROGRESS: "Bajarilmoqda",
    TaskStatus.IN_REVIEW: "Koʻrikda",
    TaskStatus.COMPLETED: "Yakunlangan",
    TaskStatus.CANCELLED: "Bekor qilingan",
    TaskStatus.ARCHIVED: "Arxivlangan",
}

_CONTACT_KEYBOARD = {
    "keyboard": [[{"text": "📱 Raqamni ulashish", "request_contact": True}]],
    "resize_keyboard": True,
    "one_time_keyboard": True,
}

# ---- callback payloads -----------------------------------------------------
# Telegram caps callback_data at 64 bytes, so a compact "verb:task_id[:arg]"
# encoding is used rather than JSON. A bare uuid.hex is 32 chars, leaving room
# for the verb and one short argument.

CB_VIEW = "v"
CB_STATUS = "s"
CB_RESPOND = "r"
CB_APPROVE = "a"
CB_REJECT = "x"


def _cb(verb: str, task_id: uuid.UUID, arg: str | None = None) -> str:
    return f"{verb}:{task_id.hex}" + (f":{arg}" if arg else "")


def _parse_cb(data: str) -> tuple[str, uuid.UUID, str | None] | None:
    """Decode `verb:task_hex[:arg]`; None when malformed."""
    parts = (data or "").split(":")
    if len(parts) < 2:
        return None
    try:
        task_id = uuid.UUID(hex=parts[1])
    except ValueError:
        return None
    return parts[0], task_id, parts[2] if len(parts) > 2 else None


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
        payload: dict[str, object] = {"chat_id": chat_id, "text": text}
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        else:
            # Drop the contact keyboard once the handshake is over.
            payload["reply_markup"] = {"remove_keyboard": True}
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

    async def aclose(self) -> None:
        await self._client.aclose()


def _extract_token(text: str) -> str | None:
    """Pull the nonce out of `/start <token>` (Telegram sends it as one arg)."""
    parts = (text or "").strip().split(maxsplit=1)
    if not parts or not parts[0].startswith("/start"):
        return None
    return parts[1].strip() if len(parts) > 1 and parts[1].strip() else None


async def handle_start(client: TelegramClient, chat_id: int, text: str) -> None:
    token = _extract_token(text)
    if token is None:
        await client.send_message(chat_id, MSG_NO_TOKEN)
        return

    async with AsyncSessionLocal() as db:
        try:
            await service.resolve_token(db, token)
        except service.TokenNotFound:
            await client.send_message(chat_id, MSG_INVALID)
            return
        except service.TokenExpired:
            await client.send_message(chat_id, MSG_EXPIRED)
            return
        except service.TokenAlreadyUsed:
            await client.send_message(chat_id, MSG_USED)
            return

    _pending[chat_id] = token
    await client.send_message(chat_id, MSG_ASK_CONTACT, reply_markup=_CONTACT_KEYBOARD)


async def handle_contact(
    client: TelegramClient, chat_id: int, contact: dict, from_user_id: int
) -> None:
    token = _pending.get(chat_id)
    if token is None:
        await client.send_message(chat_id, MSG_NO_TOKEN)
        return

    # A user can forward someone else's contact card; only their own proves
    # ownership of the number.
    contact_user_id = contact.get("user_id")
    if contact_user_id is not None and int(contact_user_id) != int(from_user_id):
        await client.send_message(chat_id, MSG_CONTACT_NOT_OWN)
        return

    phone = contact.get("phone_number") or ""

    async with AsyncSessionLocal() as db:
        try:
            await service.verify_and_bind(db, token, int(from_user_id), phone)
        except service.PhoneMismatch:
            # Token stays pending — let the user retry without a new deeplink.
            await client.send_message(chat_id, MSG_MISMATCH, reply_markup=_CONTACT_KEYBOARD)
            return
        except service.AlreadyLinked:
            _pending.pop(chat_id, None)
            await client.send_message(chat_id, MSG_ALREADY_LINKED)
            return
        except service.TokenExpired:
            _pending.pop(chat_id, None)
            await client.send_message(chat_id, MSG_EXPIRED)
            return
        except service.TokenAlreadyUsed:
            _pending.pop(chat_id, None)
            await client.send_message(chat_id, MSG_USED)
            return
        except service.TokenNotFound:
            _pending.pop(chat_id, None)
            await client.send_message(chat_id, MSG_INVALID)
            return

    _pending.pop(chat_id, None)
    await client.send_message(chat_id, MSG_LINKED)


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
    """Task detail message body."""
    lines = [f"📌 {task.title}", f"Holat: {STATUS_NAMES.get(task.status, task.status)}"]
    if task.description:
        desc = task.description
        lines.append("")
        lines.append(desc[:600] + ("…" if len(desc) > 600 else ""))
    if task.deadline:
        lines.append("")
        lines.append(f"⏰ Muddat: {task.deadline:%Y-%m-%d %H:%M}")
    return "\n".join(lines)


def build_task_keyboard(task) -> dict | None:
    """Inline buttons for the actions currently legal on `task`.

    Status buttons come from STATUS_TRANSITIONS via `allowed_status_targets`,
    so a task that has already moved on simply stops offering them. Review
    buttons appear only in IN_REVIEW; the reviewer permission itself is
    enforced by the backend when the button is pressed, not here — this only
    decides what is worth showing.
    """
    rows: list[list[dict]] = []

    status_row = [
        {
            "text": STATUS_LABELS[target],
            "callback_data": _cb(CB_STATUS, task.id, target.value),
        }
        for target in actions.allowed_status_targets(task)
        if target in STATUS_LABELS
    ]
    if status_row:
        rows.append(status_row)

    if task.status == TaskStatus.IN_PROGRESS:
        rows.append(
            [{"text": "💬 Javob yuborish", "callback_data": _cb(CB_RESPOND, task.id)}]
        )

    if task.status == TaskStatus.IN_REVIEW:
        rows.append(
            [
                {"text": "✅ Tasdiqlash", "callback_data": _cb(CB_APPROVE, task.id)},
                {"text": "↩️ Rad etish", "callback_data": _cb(CB_REJECT, task.id)},
            ]
        )

    return {"inline_keyboard": rows} if rows else None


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
                await client.send_message(chat_id, exc.detail)
                return
            await _ack()
            await _send_task(client, chat_id, updated)
            return

        if verb == CB_RESPOND:
            _awaiting_response[chat_id] = task_id
            await _ack()
            await client.send_message(chat_id, MSG_ASK_RESPONSE)
            return

        if verb == CB_APPROVE:
            try:
                await actions.approve(db, user=user, task_id=task_id)
            except actions.ActionError as exc:
                await _ack()
                await client.send_message(chat_id, exc.detail)
                return
            await _ack()
            await client.send_message(chat_id, MSG_APPROVED)
            return

        if verb == CB_REJECT:
            _awaiting_reject[chat_id] = task_id
            await _ack()
            await client.send_message(chat_id, MSG_ASK_REJECT_REASON)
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
        await client.send_message(chat_id, MSG_ASK_REJECT_REASON)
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
            await client.send_message(chat_id, exc.detail)
            return

    await client.send_message(chat_id, MSG_REJECTED)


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
        await client.send_message(chat_id, MSG_ASK_RESPONSE)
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
                await client.send_message(chat_id, exc.detail)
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
            await client.send_message(chat_id, exc.detail)
            return

    _awaiting_response.pop(chat_id, None)
    await client.send_message(chat_id, MSG_RESPONSE_SENT)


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
            await client.send_message(chat_id, str(exc))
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
    if text.startswith("/start"):
        await handle_start(client, chat_id, text)
        return

    # Linking always wins: a half-finished handshake must not be hijacked by a
    # phase-2 flow, and the contact step is the only way out of `_pending`.
    if chat_id in _pending:
        await client.send_message(chat_id, MSG_ASK_CONTACT, reply_markup=_CONTACT_KEYBOARD)
        return

    if chat_id in _awaiting_reject:
        await handle_reject_reason(client, chat_id, from_user_id, text)
        return

    if message.get("voice") or message.get("audio"):
        await handle_voice(client, chat_id, from_user_id, message)
        return

    if chat_id in _awaiting_response:
        await handle_response_message(client, chat_id, from_user_id, message)
        return

    await client.send_message(chat_id, MSG_NO_TOKEN)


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
