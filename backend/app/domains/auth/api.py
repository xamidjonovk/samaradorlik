from datetime import datetime, timedelta, timezone
from typing import Optional

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import (
    get_bootstrap_user,
    get_current_user,
    get_setup_user,
    require_roles,
)
from app.domains.auth.schemas import (
    BootstrapLoginResponse,
    ChangeOwnPasswordRequest,
    ChangePasswordRequest,
    ImpersonateRequest,
    ImpersonatorBrief,
    LoginRequest,
    PasswordChangeRequiredResponse,
    RefreshRequest,
    Setup2FAResponse,
    TokenResponse,
    UserBrief,
    Verify2FARequest,
)
from app.domains.auth.policy import ResolvedTokenPolicy, get_token_policy
from app.domains.users.models import User
from app.domains.users.service import track_refresh, untrack_refresh
from app.shared.audit import publisher as audit_publisher
from app.shared.audit.events import AuditEvent
from app.shared.core.config import settings
from app.shared.core.rbac import Role
from app.shared.core.security import (
    create_access_token,
    get_impersonator_id,
    create_bootstrap_token,
    create_password_change_token,
    create_refresh_token,
    generate_totp_secret,
    get_totp_uri,
    hash_password,
    verify_password,
    verify_password_change_token,
    verify_token,
    verify_totp,
)
from app.shared.db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


def _get_redis():
    return aioredis.from_url(settings.REDIS_URL, decode_responses=True)


async def _load_active_user(db: AsyncSession, user_id) -> Optional[User]:
    """Active, non-deleted user by id, or None."""
    result = await db.execute(
        select(User).where(
            User.id == user_id,
            User.is_active == True,
            User.deleted_at.is_(None),
        )
    )
    return result.scalar_one_or_none()


async def _issue_session_tokens(
    redis_client,
    user: User,
    policy: ResolvedTokenPolicy,
    mobile: bool = False,
    impersonator: Optional[User] = None,
) -> TokenResponse:
    """Mint an access+refresh pair using the admin-controlled token policy,
    store + track the refresh token in Redis, and build the TokenResponse.

    Single source of truth for TTLs so the JWT `exp`, the Redis `setex`, and
    the `expires_in` response can never drift apart.

    `impersonator` set → the pair is stamped with the acting super_admin's id
    (`imp` claim) and the response carries `impersonator` so the UI can render
    the banner + terminate control. TTLs are unchanged: an impersonated session
    behaves like a normal one and is ended explicitly via /auth/impersonate/stop.
    """
    access_minutes = policy.access_token_ttl_min
    refresh_days = policy.mobile_refresh_ttl_days if mobile else policy.refresh_token_ttl_days
    impersonator_id = str(impersonator.id) if impersonator else None

    access_token = create_access_token(
        str(user.id),
        expires_delta=timedelta(minutes=access_minutes),
        token_version=user.token_version,
        impersonator_id=impersonator_id,
    )
    refresh_token, _ = create_refresh_token(
        str(user.id), expires_days=refresh_days, impersonator_id=impersonator_id
    )
    await redis_client.setex(
        f"refresh:{refresh_token[:32]}",
        refresh_days * 86400,
        str(user.id),
    )
    await track_refresh(redis_client, user.id, refresh_token)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=access_minutes * 60,
        user=UserBrief.model_validate(user),
        impersonator=(
            ImpersonatorBrief.model_validate(impersonator) if impersonator else None
        ),
    )


async def _check_brute_force(redis_client, ip: str):
    attempts = await redis_client.get(f"login_attempts:{ip}")
    if attempts and int(attempts) >= settings.MAX_LOGIN_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many attempts. Try again in {settings.LOGIN_LOCKOUT_MINUTES} minutes.",
        )


async def _increment_attempts(redis_client, ip: str):
    key = f"login_attempts:{ip}"
    await redis_client.incr(key)
    await redis_client.expire(key, settings.LOGIN_LOCKOUT_MINUTES * 60)


async def _clear_attempts(redis_client, ip: str):
    await redis_client.delete(f"login_attempts:{ip}")


@router.post("/login")
async def login(request: Request, body: LoginRequest, db: AsyncSession = Depends(get_db)):
    """Returns either TokenResponse (success) or BootstrapLoginResponse
    (rahbar/super_admin who hasn't enabled 2FA yet — must complete setup first)."""
    redis_client = _get_redis()
    ip = request.client.host

    await _check_brute_force(redis_client, ip)

    result = await db.execute(
        select(User).where(
            User.username == body.username.lower(),
            User.is_active == True,
            User.deleted_at.is_(None),
        )
    )
    user = result.scalar_one_or_none()

    if not user or not verify_password(body.password, user.hashed_password):
        await _increment_attempts(redis_client, ip)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    mandatory_2fa = False # user.role in (Role.SUPER_ADMIN,Role.RAHBAR)

    # First-login bootstrap path: rahbar/super_admin without 2FA enabled yet.
    # Issue a short-lived bootstrap token scoped to /auth/2fa/setup + /auth/2fa/verify.
    if mandatory_2fa and not user.totp_enabled:
        await _clear_attempts(redis_client, ip)
        token, jti = create_bootstrap_token(str(user.id))
        await redis_client.setex(
            f"bootstrap:{jti}",
            settings.BOOTSTRAP_TOKEN_EXPIRE_MINUTES * 60,
            str(user.id),
        )
        return BootstrapLoginResponse(
            bootstrap_token=token,
            expires_in=settings.BOOTSTRAP_TOKEN_EXPIRE_MINUTES * 60,
            user=UserBrief.model_validate(user),
        )

    # Standard 2FA challenge: any user with totp_enabled must provide code.
    if user.totp_enabled:
        if not body.totp_code or not verify_totp(user.totp_secret, body.totp_code):
            await _increment_attempts(redis_client, ip)
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid 2FA code")

    await _clear_attempts(redis_client, ip)

    # Admin-reset password gate: user authenticated successfully, but their
    # current password is a temp value. Issue a one-shot password_change token
    # instead of the normal session — they cannot reach any other endpoint
    # until they call /auth/change-password.
    if user.must_change_password:
        token, jti = create_password_change_token(str(user.id))
        await redis_client.setex(
            f"pwchange:{jti}",
            settings.PASSWORD_CHANGE_TOKEN_EXPIRE_MINUTES * 60,
            str(user.id),
        )
        return PasswordChangeRequiredResponse(
            password_change_token=token,
            expires_in=settings.PASSWORD_CHANGE_TOKEN_EXPIRE_MINUTES * 60,
            user=UserBrief.model_validate(user),
        )

    policy = await get_token_policy(db)

    user.last_login_at = datetime.now(timezone.utc)
    await db.flush()
    await audit_publisher.publish(
        db,
        AuditEvent(
            entity_type="auth",
            entity_id=str(user.id),
            action="login",
            user_id=user.id,
            user_email=user.email,
            ip_address=request.client.host if request.client else None,
            new_data={"method": "password"},
        ),
    )
    await db.commit()

    return await _issue_session_tokens(redis_client, user, policy, mobile=body.mobile)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, db: AsyncSession = Depends(get_db)):
    user_id = verify_token(body.refresh_token, token_type="refresh")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    # An impersonated refresh token rotates into another impersonated pair —
    # otherwise the session would quietly shed its `imp` marking on rotation
    # and the admin would keep acting as the target with no banner and no
    # audit linkage.
    impersonator_id = get_impersonator_id(body.refresh_token)

    redis_client = _get_redis()
    stored = await redis_client.get(f"refresh:{body.refresh_token[:32]}")
    if not stored or stored != user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revoked")

    result = await db.execute(
        select(User).where(
            User.id == user_id,
            User.is_active == True,
            User.deleted_at.is_(None),
        )
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)

    await redis_client.delete(f"refresh:{body.refresh_token[:32]}")
    await untrack_refresh(redis_client, user.id, body.refresh_token)

    impersonator = None
    if impersonator_id:
        impersonator = await _load_active_user(db, impersonator_id)
        if not impersonator or impersonator.role != Role.SUPER_ADMIN:
            # Acting admin was deleted, deactivated or demoted while the
            # impersonation was live — refuse to extend it.
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Impersonatsiya seansi bekor qilindi",
            )

    policy = await get_token_policy(db)
    return await _issue_session_tokens(
        redis_client, user, policy, mobile=body.mobile, impersonator=impersonator
    )


@router.post("/logout")
async def logout(body: RefreshRequest):
    redis_client = _get_redis()
    # Best-effort: decode to find owner so we can untrack from their set.
    uid = verify_token(body.refresh_token, token_type="refresh")
    await redis_client.delete(f"refresh:{body.refresh_token[:32]}")
    if uid:
        await untrack_refresh(redis_client, uid, body.refresh_token)
    return {"ok": True}


@router.post("/impersonate", response_model=TokenResponse)
async def impersonate(
    request: Request,
    body: ImpersonateRequest,
    current_user: User = Depends(require_roles(Role.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """Start an impersonation session as `body.user_id` (admin foydalanuvchi panelidan).

    Only SUPER_ADMIN may call this, and only a non-super_admin target may be
    assumed — otherwise one super_admin could silently act as another, which
    would make the audit trail unreadable at exactly the privilege level where
    it matters most.

    The issued pair has normal TTLs and full target permissions (`sub` is the
    target), but carries an `imp` claim naming the acting admin. The session is
    ended explicitly via POST /auth/impersonate/stop.

    The *admin's own* session is untouched — the client keeps it and restores it
    on stop. We deliberately do not revoke or rotate it: an admin who checks a
    user's view should not be logged out of their own account.
    """
    if body.user_id == current_user.id:
        raise HTTPException(status_code=400, detail="O'zingizni impersonatsiya qilib bo'lmaydi")

    # Impersonating from inside an impersonated session would nest `imp` claims
    # and lose the original actor. Require a clean admin session.
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        if get_impersonator_id(auth_header.split(" ", 1)[1]):
            raise HTTPException(
                status_code=400,
                detail="Impersonatsiya seansidan turib boshqa foydalanuvchiga o'tib bo'lmaydi",
            )

    target = await _load_active_user(db, body.user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi")
    if target.role == Role.SUPER_ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Super adminni impersonatsiya qilib bo'lmaydi",
        )

    await audit_publisher.publish(
        db,
        AuditEvent(
            entity_type="auth",
            entity_id=str(target.id),
            action="impersonate_start",
            user_id=current_user.id,
            user_email=current_user.email,
            ip_address=request.client.host if request.client else None,
            new_data={
                "target_user_id": str(target.id),
                "target_username": target.username,
                "target_role": target.role.value if hasattr(target.role, "value") else str(target.role),
            },
        ),
    )
    await db.commit()

    policy = await get_token_policy(db)
    redis_client = _get_redis()
    return await _issue_session_tokens(
        redis_client, target, policy, mobile=body.mobile, impersonator=current_user
    )


@router.post("/impersonate/stop")
async def stop_impersonation(
    request: Request,
    body: RefreshRequest,
    db: AsyncSession = Depends(get_db),
):
    """End an impersonation session: revoke the impersonated refresh token and
    write the closing audit entry. The client then restores the admin's own
    stashed tokens.

    Authenticated by the impersonated refresh token itself rather than by
    `get_current_user`, so it still works once the impersonated *access* token
    has expired — otherwise the admin could be stranded in the target's view.
    """
    user_id = verify_token(body.refresh_token, token_type="refresh")
    impersonator_id = get_impersonator_id(body.refresh_token)
    if not user_id or not impersonator_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Impersonatsiya seansi emas",
        )

    redis_client = _get_redis()
    await redis_client.delete(f"refresh:{body.refresh_token[:32]}")
    await untrack_refresh(redis_client, user_id, body.refresh_token)

    admin = await _load_active_user(db, impersonator_id)
    await audit_publisher.publish(
        db,
        AuditEvent(
            entity_type="auth",
            entity_id=str(user_id),
            action="impersonate_stop",
            user_id=admin.id if admin else None,
            user_email=admin.email if admin else None,
            ip_address=request.client.host if request.client else None,
            new_data={"target_user_id": str(user_id)},
        ),
    )
    await db.commit()
    return {"ok": True}


@router.post("/2fa/setup", response_model=Setup2FAResponse)
async def setup_2fa(
    setup_ctx: tuple[User, Optional[str]] = Depends(get_setup_user),
    db: AsyncSession = Depends(get_db),
):
    """Generate a new TOTP secret + QR provisioning URI. Does NOT enable 2FA yet —
    client must call /2fa/verify with a code to activate. Accepts either an access
    token (user self-enrolling) or a bootstrap token (first-login for rahbar/super_admin)."""
    current_user, _bootstrap_jti = setup_ctx
    secret = generate_totp_secret()
    current_user.totp_secret = secret
    await db.commit()
    return Setup2FAResponse(secret=secret, qr_uri=get_totp_uri(secret, current_user.username))


@router.post("/2fa/verify")
async def verify_2fa(
    request: Request,
    body: Verify2FARequest,
    setup_ctx: tuple[User, Optional[str]] = Depends(get_setup_user),
    db: AsyncSession = Depends(get_db),
):
    """Confirm a TOTP code against the stored secret, enable 2FA on the account.
    If called with a bootstrap token, consume it and return a full access+refresh pair."""
    current_user, bootstrap_jti = setup_ctx

    if not current_user.totp_secret or not verify_totp(current_user.totp_secret, body.totp_code):
        raise HTTPException(status_code=400, detail="Invalid TOTP code")

    current_user.totp_enabled = True
    current_user.last_login_at = datetime.now(timezone.utc)
    await db.flush()
    await audit_publisher.publish(
        db,
        AuditEvent(
            entity_type="auth",
            entity_id=str(current_user.id),
            action="login",
            user_id=current_user.id,
            user_email=current_user.email,
            ip_address=request.client.host if request.client else None,
            new_data={"method": "totp"},
        ),
    )
    await db.commit()

    redis_client = _get_redis()

    # Bootstrap flow: swap bootstrap token for real access + refresh pair.
    if bootstrap_jti:
        await redis_client.delete(f"bootstrap:{bootstrap_jti}")
        policy = await get_token_policy(db)
        return await _issue_session_tokens(redis_client, current_user, policy)

    # Self-service flow (already authenticated): just confirm activation.
    return {"ok": True}


@router.post("/change-password", response_model=TokenResponse)
async def change_password(
    request: Request,
    body: ChangePasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    """Consume a password_change token (issued by /auth/login when
    user.must_change_password is true), set a new password, clear the flag,
    and return a normal access+refresh pair."""
    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    token = auth_header.split(" ", 1)[1]

    decoded = verify_password_change_token(token)
    if not decoded:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired password-change token")
    user_id, jti = decoded

    redis_client = _get_redis()
    alive = await redis_client.get(f"pwchange:{jti}")
    if not alive:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Password-change token revoked or already used")

    if len(body.new_password) < 8 or len(body.new_password) > 128:
        raise HTTPException(status_code=400, detail="Password must be 8–128 characters")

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

    # Reject reusing the temp password — admin-set value should never become
    # the long-lived one.
    if verify_password(body.new_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="New password must differ from the temporary password")

    now = datetime.now(timezone.utc)
    user.hashed_password = hash_password(body.new_password)
    user.must_change_password = False
    user.password_changed_at = now
    user.last_login_at = now

    await db.flush()
    await audit_publisher.publish(
        db,
        AuditEvent(
            entity_type="user",
            entity_id=str(user.id),
            action="password_changed",
            user_id=user.id,
            user_email=user.email,
            ip_address=request.client.host if request.client else None,
            new_data={"trigger": "post_admin_reset"},
        ),
    )
    await db.commit()

    await redis_client.delete(f"pwchange:{jti}")

    policy = await get_token_policy(db)
    return await _issue_session_tokens(redis_client, user, policy)


@router.post("/me/password", response_model=dict)
async def change_own_password(
    request: Request,
    body: ChangeOwnPasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Xodimning o'z parolini almashtirishi (tizimga kirgan holatda).

    `/auth/change-password` dan farqi: u faqat admin qo'ygan vaqtinchalik
    parolni almashtirish uchun, bir martalik `password_change_token` bilan
    ishlaydi. Bu yerda esa oddiy seans ishlatiladi — hisoblar hammaga bir xil
    dastlabki parol bilan yaratilgani uchun xodim uni istalgan paytda
    o'zgartira olishi kerak.

    Seanslar bekor qilinmaydi (`token_version` oshirilmaydi): xodim o'z
    parolini o'zgartirgan zahoti tizimdan chiqib qolsa, buni «xato»
    deb qabul qiladi.
    """
    if not verify_password(body.current_password, current_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Joriy parol noto'g'ri",
        )
    if body.current_password == body.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Yangi parol joriy paroldan farq qilishi kerak",
        )

    current_user.hashed_password = hash_password(body.new_password)
    current_user.must_change_password = False
    current_user.password_changed_at = datetime.now(timezone.utc)

    await db.flush()
    await audit_publisher.publish(
        db,
        AuditEvent(
            entity_type="user",
            entity_id=str(current_user.id),
            action="password_changed",
            user_id=current_user.id,
            user_email=current_user.email,
            ip_address=request.client.host if request.client else None,
            new_data={"trigger": "self_service"},
        ),
    )
    await db.commit()
    return {"ok": True}
