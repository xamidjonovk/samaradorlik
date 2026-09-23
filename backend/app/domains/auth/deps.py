from typing import Optional

import redis.asyncio as aioredis
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.users.models import User
from app.shared.core.config import settings
from app.shared.core.rbac import Permission, Role, has_permission
from app.shared.core.security import (
    verify_access_token,
    verify_bootstrap_token,
)
from app.shared.db.session import get_db
from app.domains.permissions import service as perm_service

_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    token = credentials.credentials
    decoded = verify_access_token(token)
    if not decoded:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    user_id, token_version = decoded
    result = await db.execute(
        select(User).where(
            User.id == user_id,
            User.is_active == True,
            User.deleted_at.is_(None),
        )
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if user.token_version != token_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked")
    return user


async def get_current_user_media(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> User:
    """Same as get_current_user but also accepts the access_token cookie.
    Use only on GET endpoints consumed by media tags (<audio>, <video>,
    <img>) which cannot set the Authorization header. Header takes
    precedence; cookie is the fallback."""
    auth = request.headers.get("authorization") or ""
    token: Optional[str] = None
    if auth.lower().startswith("bearer "):
        token = auth.split(None, 1)[1].strip() or None
    if not token:
        token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    decoded = verify_access_token(token)
    if not decoded:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    user_id, token_version = decoded
    result = await db.execute(
        select(User).where(
            User.id == user_id,
            User.is_active == True,
            User.deleted_at.is_(None),
        )
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if user.token_version != token_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked")
    return user


async def get_bootstrap_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> tuple[User, str]:
    """Accepts a bootstrap-scoped token. Used by /auth/2fa/setup + /auth/2fa/verify only.
    Returns (user, jti) — caller is expected to consume the jti on verify."""
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    token = credentials.credentials
    result_tuple = verify_bootstrap_token(token)
    if not result_tuple:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired bootstrap token")

    user_id, jti = result_tuple
    redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    alive = await redis_client.get(f"bootstrap:{jti}")
    if not alive:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bootstrap token revoked or already used")

    result = await db.execute(
        select(User).where(
            User.id == user_id,
            User.is_active == True,
            User.deleted_at.is_(None),
        )
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user, jti


async def get_setup_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> tuple[User, Optional[str]]:
    """Accepts either an access token (self-service 2FA setup) or a bootstrap token
    (first-login 2FA setup for rahbar/super_admin). Returns (user, bootstrap_jti | None)."""
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    token = credentials.credentials

    bootstrap = verify_bootstrap_token(token)
    if bootstrap:
        user_id, jti = bootstrap
        redis_client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        alive = await redis_client.get(f"bootstrap:{jti}")
        if not alive:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bootstrap token revoked or already used")
        result = await db.execute(
            select(User).where(
                User.id == user_id,
                User.is_active == True,
                User.deleted_at.is_(None),
            )
        )
        user = result.scalar_one_or_none()
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
        return user, jti

    decoded = verify_access_token(token)
    if not decoded:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    user_id, token_version = decoded
    result = await db.execute(
        select(User).where(
            User.id == user_id,
            User.is_active == True,
            User.deleted_at.is_(None),
        )
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if user.token_version != token_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked")
    return user, None


def require_roles(*roles: Role):
    async def _check(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return current_user
    return _check


def require_permission(permission: Permission):
    """FastAPI dependency factory — DB-backed async permission check with Redis cache."""
    async def _check(
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        allowed = await perm_service.has_permission(current_user, permission, db=db, redis=redis)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing permission: {permission}",
            )
        return current_user
    return _check

def require_nav(module: str):
    """FastAPI dependency factory — gate a whole router on ``nav:<module>``.

    Applied at ``include_router`` time in ``main.py`` so the sidebar, the
    frontend route guard and the API all agree on one key. Feature-level
    permissions inside each router still apply on top of this.
    """
    from app.domains.permissions.nav import nav_key

    key = nav_key(module)

    async def _check(
        current_user: User = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> User:
        redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        allowed = await perm_service.has_permission(current_user, key, db=db, redis=redis)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing permission: {key}",
            )
        return current_user
    return _check


def require_ai_level_access():
    """AI Kengash is available to seniority levels 1–3 and administrators."""
    async def _check(current_user: User = Depends(get_current_user)) -> User:
        role = getattr(getattr(current_user, "role", None), "value", getattr(current_user, "role", ""))
        if role == "super_admin" or (current_user.level is not None and current_user.level <= 3):
            return current_user
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="AI Kengash faqat 1–3 darajali xodimlar uchun")
    return _check


def get_redis_client():
    return aioredis.from_url(settings.REDIS_URL, decode_responses=True)
