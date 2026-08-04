"""Telegram account linking — ORM models (samaradorlik-47k.1 / TG-1).

A `telegram_link` row is a single-use handshake record: the API issues a nonce
token bound to (user_id, phone), the bot resolves that token when the user taps
the deeplink, and the row is consumed once the shared contact's phone matches.
The durable result of a successful handshake is `users.telegram_user_id`.
"""
import enum
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    String,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.session import Base


#: Nonce token lifetime. The user has this long to tap the deeplink and share
#: their contact before the link must be reissued.
#:
#: 15 daqiqa amalda kam edi: xodim birinchi kirganda havolani oladi, telefonini
#: qo'lga oladi, Telegramni ochadi — shu orada muddat tugab, «Havola muddati
#: tugagan» xatosi chiqardi. Bir soat bitta o'tirishga yetadi; token baribir
#: bir martalik va bog'langan zahoti kuyadi, shuning uchun uzaytirish
#: xavfsizlikni sezilarli o'zgartirmaydi.
LINK_TOKEN_TTL_MINUTES = 60


class TelegramLinkStatus(str, enum.Enum):
    PENDING = "pending"
    LINKED = "linked"
    EXPIRED = "expired"
    REJECTED = "rejected"


def _default_expires_at() -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=LINK_TOKEN_TTL_MINUTES)


class TelegramLink(Base):
    __tablename__ = "telegram_link"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    #: base64url nonce, <=32 chars. Unique and single-use — consumed on bind.
    token: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )

    #: Normalized to +998######### before storage; compared against the phone
    #: Telegram reports in the shared contact.
    phone: Mapped[str] = mapped_column(String(20), nullable=False)

    #: Bound on successful verify; null while pending.
    telegram_user_id: Mapped[int | None] = mapped_column(BigInteger)

    status: Mapped[TelegramLinkStatus] = mapped_column(
        SAEnum(TelegramLinkStatus, name="telegramlinkstatus"),
        default=TelegramLinkStatus.PENDING,
        nullable=False,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_default_expires_at, nullable=False
    )

    def is_expired(self, now: datetime | None = None) -> bool:
        now = now or datetime.now(timezone.utc)
        expires = self.expires_at
        # Postgres returns tz-aware, but a freshly-constructed unflushed row in
        # SQLite/unit context may be naive — normalize before comparing.
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        return expires <= now
