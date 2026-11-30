from datetime import datetime, timedelta, timezone
from typing import Optional, Any
import uuid

from jose import JWTError, jwt
import bcrypt
import pyotp

from app.shared.core.config import settings


def hash_password(password: str) -> str:
    # bcrypt max 72 bytes; truncate for safety
    pw = password.encode("utf-8")[:72]
    return bcrypt.hashpw(pw, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8")[:72], hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(
    subject: Any,
    expires_delta: Optional[timedelta] = None,
    token_version: int = 0,
    impersonator_id: Optional[Any] = None,
) -> str:
    """Standard session access token.

    `impersonator_id`, when given, marks the token as an impersonation session:
    `sub` stays the *target* user (so every downstream permission check sees the
    target), while `imp` records which super_admin is actually driving it. The
    claim is what makes the audit trail honest and what the UI reads to show the
    "impersonatsiya" banner + terminate control.
    """
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload = {
        "sub": str(subject),
        "exp": expire,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "v": int(token_version),
    }
    if impersonator_id is not None:
        payload["imp"] = str(impersonator_id)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(
    subject: Any,
    mobile: bool = False,
    expires_days: Optional[int] = None,
    impersonator_id: Optional[Any] = None,
) -> tuple[str, datetime]:
    # expires_days, when given, overrides the env-constant default — callers
    # pass the admin-controlled TTL from the token_policy table.
    if expires_days is not None:
        days = expires_days
    else:
        days = settings.MOBILE_REFRESH_TOKEN_EXPIRE_DAYS if mobile else settings.REFRESH_TOKEN_EXPIRE_DAYS
    expire = datetime.now(timezone.utc) + timedelta(days=days)
    payload = {"sub": str(subject), "exp": expire, "type": "refresh", "jti": str(uuid.uuid4())}
    # Carried through rotation so a refreshed impersonation session stays
    # marked as one instead of silently becoming a normal session.
    if impersonator_id is not None:
        payload["imp"] = str(impersonator_id)
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return token, expire


def create_bootstrap_token(subject: Any) -> tuple[str, str]:
    """Short-lived token scoped to /auth/2fa/setup + /auth/2fa/verify only.
    Used when a rahbar/super_admin logs in before 2FA is enabled.
    Returns (token, jti) — jti stored in Redis for single-use enforcement."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.BOOTSTRAP_TOKEN_EXPIRE_MINUTES)
    jti = str(uuid.uuid4())
    payload = {"sub": str(subject), "exp": expire, "type": "bootstrap", "jti": jti}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM), jti


def create_password_change_token(subject: Any) -> tuple[str, str]:
    """Short-lived token scoped to /auth/change-password only. Issued at login
    when user.must_change_password is true (admin reset the password). Returns
    (token, jti) — jti tracked in Redis for single-use enforcement."""
    expire = datetime.now(timezone.utc) + timedelta(
        minutes=settings.PASSWORD_CHANGE_TOKEN_EXPIRE_MINUTES
    )
    jti = str(uuid.uuid4())
    payload = {"sub": str(subject), "exp": expire, "type": "password_change", "jti": jti}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM), jti


def verify_password_change_token(token: str) -> Optional[tuple[str, str]]:
    """Returns (user_id, jti) if valid password_change token, else None."""
    try:
        payload = decode_token(token)
        if payload.get("type") != "password_change":
            return None
        return payload.get("sub"), payload.get("jti")
    except JWTError:
        return None


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


def verify_token(token: str, token_type: str = "access") -> Optional[str]:
    try:
        payload = decode_token(token)
        if payload.get("type") != token_type:
            return None
        return payload.get("sub")
    except JWTError:
        return None


def verify_access_token(token: str) -> Optional[tuple[str, int]]:
    """Validate an access token and return (user_id, token_version).
    Returns None on invalid/expired/wrong-type tokens."""
    try:
        payload = decode_token(token)
        if payload.get("type") != "access":
            return None
        sub = payload.get("sub")
        if not sub:
            return None
        # Legacy tokens issued before token_version existed default to v=0.
        return sub, int(payload.get("v", 0))
    except JWTError:
        return None


def get_impersonator_id(token: str) -> Optional[str]:
    """Return the `imp` claim (acting super_admin id) of an access/refresh
    token, or None for an ordinary session. Does not re-validate the token —
    callers verify it first."""
    try:
        return decode_token(token).get("imp")
    except JWTError:
        return None


def verify_bootstrap_token(token: str) -> Optional[tuple[str, str]]:
    """Returns (user_id, jti) if valid bootstrap token, else None."""
    try:
        payload = decode_token(token)
        if payload.get("type") != "bootstrap":
            return None
        return payload.get("sub"), payload.get("jti")
    except JWTError:
        return None


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def verify_totp(secret: str, code: str) -> bool:
    totp = pyotp.TOTP(secret)
    return totp.verify(code, valid_window=1)


def get_totp_uri(secret: str, email: str) -> str:
    totp = pyotp.TOTP(secret)
    return totp.provisioning_uri(name=email, issuer_name="Hokimiyat Tizimi")
