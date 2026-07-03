from datetime import datetime

from sqlalchemy import DateTime, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.session import Base


# Singleton row id — the token policy is global, one row only (mirrors
# calendar.SystemConfig). Reads fall back to app.shared.core.config constants
# when the row is missing, so the app is never blocked on a DB seed.
TOKEN_POLICY_SINGLETON_ID = 1


class TokenPolicy(Base):
    """Admin-controllable token lifetimes (TTL). Global singleton.

    Only session-length TTLs are stored here — access + refresh (web/mobile).
    The short-lived security tokens (bootstrap 2FA, password-change) stay as
    env constants in Settings and are intentionally NOT admin-editable.
    """

    __tablename__ = "token_policy"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=TOKEN_POLICY_SINGLETON_ID)
    access_token_ttl_min: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    refresh_token_ttl_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    mobile_refresh_ttl_days: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=func.now(), onupdate=func.now()
    )
