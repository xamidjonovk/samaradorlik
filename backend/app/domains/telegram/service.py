"""Telegram linking — domain service (samaradorlik-47k.2 / TG-2).

Single source of truth for the linking handshake. Both the authenticated API
router and the long-poll bot worker call into here; the bot holds no business
logic of its own.

Handshake invariants:
  - token is a base64url nonce, unique, and **single-use** — consumed the moment
    a bind succeeds, so a replayed `/start` is rejected.
  - a token past `expires_at` never binds; it is marked EXPIRED on sight.
  - phones are normalized on both sides before comparison, because Telegram
    reports contacts without the `+` prefix.
  - a mismatched contact does **not** burn the token: status stays PENDING so
    the user can retry sharing the right contact until expiry.
"""
from __future__ import annotations

import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.telegram.models import (
    LINK_TOKEN_TTL_MINUTES,
    TelegramLink,
    TelegramLinkStatus,
)
from app.domains.telegram.schemas import normalize_phone
from app.domains.users.models import User
from app.shared.core.config import settings

logger = logging.getLogger(__name__)

#: 18 random bytes -> 24 base64url chars, within the token column's 32.
_TOKEN_BYTES = 18


class LinkError(Exception):
    """Base for handshake failures the bot renders as user-facing replies."""


class TokenNotFound(LinkError):
    pass


class TokenExpired(LinkError):
    pass


class TokenAlreadyUsed(LinkError):
    pass


class PhoneMismatch(LinkError):
    """Ulashilgan kontakt havoladagi raqamga mos kelmadi.

    `expected` — havolani olishda kiritilgan raqam. Bot uni niqoblab
    koʻrsatadi: «mos kelmadi» deb qoʻyaverish foydalanuvchini nima qilishini
    bilmay qoldiradi, chunki u qaysi raqamni yozganini eslamaydi.
    """

    def __init__(self, message: str, expected: str | None = None) -> None:
        super().__init__(message)
        self.expected = expected


class AlreadyLinked(LinkError):
    """The Telegram account is already bound to a (different) platform user."""


def generate_token() -> str:
    return secrets.token_urlsafe(_TOKEN_BYTES)


def build_deeplink(token: str) -> str:
    bot = (settings.TELEGRAM_BOT_USERNAME or "").lstrip("@")
    return f"https://t.me/{bot}?start={token}"


async def issue_token(db: AsyncSession, user_id: uuid.UUID, phone: str) -> TelegramLink:
    """Issue a fresh nonce for `user_id`, superseding any pending link.

    Re-initiating is how the UI offers "reissue" after an expiry, so previous
    PENDING rows for this user are marked EXPIRED rather than left dangling —
    otherwise an old deeplink would stay live alongside the new one.
    """
    normalized = normalize_phone(phone)

    await db.execute(
        update(TelegramLink)
        .where(
            TelegramLink.user_id == user_id,
            TelegramLink.status == TelegramLinkStatus.PENDING,
        )
        .values(status=TelegramLinkStatus.EXPIRED)
    )

    now = datetime.now(timezone.utc)
    link = TelegramLink(
        token=generate_token(),
        user_id=user_id,
        phone=normalized,
        status=TelegramLinkStatus.PENDING,
        created_at=now,
        expires_at=now + timedelta(minutes=LINK_TOKEN_TTL_MINUTES),
    )
    db.add(link)
    await db.commit()
    await db.refresh(link)
    logger.info("telegram link issued user=%s link=%s", user_id, link.id)
    return link


async def resolve_token(db: AsyncSession, token: str) -> TelegramLink:
    """Look up a token for the bot's `/start` handler.

    Raises the specific LinkError the bot maps to a reply. Expiry is persisted
    here so a stale row stops showing as PENDING in the status endpoint.
    """
    result = await db.execute(select(TelegramLink).where(TelegramLink.token == token))
    link = result.scalar_one_or_none()
    if link is None:
        raise TokenNotFound("Unknown link token")

    if link.status == TelegramLinkStatus.LINKED:
        raise TokenAlreadyUsed("This link token has already been used")

    if link.is_expired():
        if link.status != TelegramLinkStatus.EXPIRED:
            link.status = TelegramLinkStatus.EXPIRED
            await db.commit()
        raise TokenExpired("This link token has expired")

    if link.status == TelegramLinkStatus.EXPIRED:
        raise TokenExpired("This link token has expired")

    return link


async def find_pending_by_phone(db: AsyncSession, shared_phone: str) -> TelegramLink | None:
    """Eng oxirgi kutayotgan (PENDING, muddati tugamagan) havola — raqam bo'yicha.

    NEGA KERAK: bot `/start <token>` dan keyin tokenni xotirasida (chat_id ->
    token) saqlaydi. Bot qayta ishga tushsa yoki bir nechta nusxada ishlasa,
    kontakt kelganida o'sha xotira bo'sh bo'ladi va foydalanuvchi «Hisobingiz
    hali bogʻlanmagan» degan javob oladi — havola to'g'ri bo'lsa ham. Eng
    ko'p uchragan «telegramda link xato» shikoyati aynan shu.

    Xavfsizlik pasaymaydi: bot kontakt haqiqatan yuboruvchining o'ziniki
    ekanini allaqachon tekshiradi (`contact.user_id == from_user_id`), bu
    yerda esa faqat o'sha raqamga ATAYLAB havola olingan (PENDING) qator
    topiladi. Ya'ni ikki shart baribir bajariladi: raqam egasi shu Telegram
    hisobi, va o'sha raqam uchun tizimdan havola olingan.
    """
    try:
        normalized = normalize_phone(shared_phone)
    except ValueError:
        return None

    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(TelegramLink)
        .where(
            TelegramLink.phone == normalized,
            TelegramLink.status == TelegramLinkStatus.PENDING,
            TelegramLink.expires_at > now,
        )
        .order_by(TelegramLink.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def verify_and_bind(
    db: AsyncSession,
    token: str,
    telegram_user_id: int,
    shared_phone: str,
) -> TelegramLink:
    """Verify the shared contact against the stored phone, then bind.

    On success the token is consumed (status LINKED) and the durable binding
    lands on `users.telegram_user_id`.
    """
    link = await resolve_token(db, token)

    try:
        shared = normalize_phone(shared_phone)
    except ValueError:
        # An unparseable contact is a mismatch, not a crash — the bot asks again.
        raise PhoneMismatch("Shared contact is not a valid Uzbek phone number")

    if shared != link.phone:
        # Deliberately keep the link PENDING so the user may retry before expiry.
        logger.info("telegram link phone mismatch link=%s", link.id)
        raise PhoneMismatch(
            "Shared contact does not match the phone you entered",
            expected=link.phone,
        )

    # Guard the unique constraint on users.telegram_user_id: this Telegram
    # account may already belong to someone else.
    existing = await db.execute(
        select(User).where(User.telegram_user_id == telegram_user_id)
    )
    owner = existing.scalar_one_or_none()
    if owner is not None and owner.id != link.user_id:
        raise AlreadyLinked("This Telegram account is already linked to another user")

    link.telegram_user_id = telegram_user_id
    link.status = TelegramLinkStatus.LINKED

    await db.execute(
        update(User).where(User.id == link.user_id).values(telegram_user_id=telegram_user_id)
    )
    await db.commit()
    await db.refresh(link)
    logger.info("telegram link bound user=%s tg=%s", link.user_id, telegram_user_id)
    return link


async def get_status(db: AsyncSession, user: User) -> TelegramLink | None:
    """Most recent link row for `user`, expiring it lazily if stale.

    The web/mobile screens poll this while the user is in Telegram.
    """
    result = await db.execute(
        select(TelegramLink)
        .where(TelegramLink.user_id == user.id)
        .order_by(TelegramLink.created_at.desc())
        .limit(1)
    )
    link = result.scalar_one_or_none()
    if link is None:
        return None

    if link.status == TelegramLinkStatus.PENDING and link.is_expired():
        link.status = TelegramLinkStatus.EXPIRED
        await db.commit()
        await db.refresh(link)
    return link
