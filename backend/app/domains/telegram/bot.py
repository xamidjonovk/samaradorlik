"""Telegram long-poll bot worker (samaradorlik-47k.3 / TG-3).

Phase 1 scope: account linking only. No public URL — the worker calls
`getUpdates` in a loop, so no webhook or inbound port is required.

All handshake logic lives in `service`; this module only translates Telegram
updates into service calls and service outcomes into user-facing replies.

Update flow:
    /start <token>  -> resolve_token -> reply asking for the contact, with a
                       one-tap `request_contact` keyboard.
    contact message -> verify_and_bind(token, tg_user_id, shared_phone)

The pending token is held per Telegram chat in memory between the two steps.
That state is intentionally ephemeral: on restart the user simply taps the
deeplink again, and the token itself is still validated server-side.
"""
from __future__ import annotations

import asyncio
import logging

import httpx

import app.shared.db.registry  # noqa: F401  — configure all ORM mappers
from app.domains.telegram import service
from app.shared.core.config import settings
from app.shared.db.session import AsyncSessionLocal

logger = logging.getLogger(__name__)

API_BASE = "https://api.telegram.org"

#: chat_id -> token awaiting a contact share.
_pending: dict[int, str] = {}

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

_CONTACT_KEYBOARD = {
    "keyboard": [[{"text": "📱 Raqamni ulashish", "request_contact": True}]],
    "resize_keyboard": True,
    "one_time_keyboard": True,
}


class TelegramClient:
    """Thin async wrapper over the Bot API methods this worker needs."""

    def __init__(self, token: str, timeout: int | None = None) -> None:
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


async def handle_update(client: TelegramClient, update: dict) -> None:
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

    # Any other message during phase 1 is a nudge back to the linking flow.
    if chat_id in _pending:
        await client.send_message(chat_id, MSG_ASK_CONTACT, reply_markup=_CONTACT_KEYBOARD)
    else:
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
