"""Token TTL policy loader.

Reads admin-editable session token lifetimes from the token_policy singleton
row, with a short in-process cache and a hard fallback to the env constants in
Settings. The app is never blocked on a DB read: any error or missing row
yields config defaults, preserving pre-migration behaviour.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.models import TokenPolicy, TOKEN_POLICY_SINGLETON_ID
from app.shared.core.config import settings

logger = logging.getLogger(__name__)

# Cache TTL — token issuance is hot, and policy changes are rare + not
# safety-critical to propagate instantly (new logins pick up the change within
# this window; a bump via token_version is the immediate kill-switch).
_CACHE_TTL_SECONDS = 30


@dataclass(frozen=True)
class ResolvedTokenPolicy:
    access_token_ttl_min: int
    refresh_token_ttl_days: int
    mobile_refresh_ttl_days: int


def _fallback() -> ResolvedTokenPolicy:
    return ResolvedTokenPolicy(
        access_token_ttl_min=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        refresh_token_ttl_days=settings.REFRESH_TOKEN_EXPIRE_DAYS,
        mobile_refresh_ttl_days=settings.MOBILE_REFRESH_TOKEN_EXPIRE_DAYS,
    )


# (value, expires_at) — module-level cache shared across requests in a worker.
_cache: tuple[ResolvedTokenPolicy, float] | None = None


def invalidate_cache() -> None:
    """Drop the cached policy so the next read hits the DB. Called after an
    admin PUT. Note: this clears the cache only in the process that served the
    PUT. The API currently runs as a single uvicorn process, so that is the
    whole app; if it is ever scaled to multiple workers, other workers still
    pick up the change within _CACHE_TTL_SECONDS via natural expiry."""
    global _cache
    _cache = None


async def get_token_policy(db: AsyncSession) -> ResolvedTokenPolicy:
    global _cache
    now = time.monotonic()
    if _cache is not None and _cache[1] > now:
        return _cache[0]

    try:
        row = await db.get(TokenPolicy, TOKEN_POLICY_SINGLETON_ID)
        if row is None:
            resolved = _fallback()
        else:
            resolved = ResolvedTokenPolicy(
                access_token_ttl_min=row.access_token_ttl_min,
                refresh_token_ttl_days=row.refresh_token_ttl_days,
                mobile_refresh_ttl_days=row.mobile_refresh_ttl_days,
            )
    except Exception:
        # Never block auth on a policy read — degrade to env constants. A failed
        # read leaves the session in a needs-rollback state, so roll it back;
        # otherwise the caller's later commit (e.g. login's last_login_at) would
        # raise PendingRollbackError and turn a valid login into a 500. Log so a
        # silent downgrade to env TTLs during a DB fault is visible in metrics.
        logger.warning("token policy read failed; using env-constant TTLs", exc_info=True)
        try:
            await db.rollback()
        except Exception:
            pass
        resolved = _fallback()
        # Do NOT cache the fallback — a transient fault shouldn't pin env TTLs
        # for the whole cache window; retry the DB on the next request.
        return resolved

    _cache = (resolved, now + _CACHE_TTL_SECONDS)
    return resolved
