from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import redis.asyncio as aioredis

from app.db.session import get_db
from app.models.user import User
from app.core.security import verify_token, verify_bootstrap_token, verify_access_token
from app.core.rbac import Role, Permission, has_permission
from app.core.config import settings

_bearer = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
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


async def get_bootstrap_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> tuple[User, str]:
    """Accepts a bootstrap-scoped token. Used by /auth/2fa/setup + /auth/2fa/verify only.
    Returns (user, jti) — caller is expected to consume the jti on verify."""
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
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> tuple[User, Optional[str]]:
    """Accepts either an access token (self-service 2FA setup) or a bootstrap token
    (first-login 2FA setup for rahbar/super_admin). Returns (user, bootstrap_jti | None)."""
    token = credentials.credentials

    # Try bootstrap first (strict scope)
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

    # Fall back to regular access token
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
    async def _check(current_user: User = Depends(get_current_user)) -> User:
        if not has_permission(current_user.role, permission):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Missing permission: {permission}")
        return current_user
    return _check


def get_redis_client():
    return aioredis.from_url(settings.REDIS_URL, decode_responses=True)
