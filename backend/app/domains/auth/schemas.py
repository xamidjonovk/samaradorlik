from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.shared.core.rbac import Role
from app.shared.identity import derive_telegram_linked


class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str
    totp_code: Optional[str] = None  # required for Rahbar/SuperAdmin
    # Mobile clients set this true to receive the longer mobile refresh TTL
    # (token_policy.mobile_refresh_ttl_days). Web omits it → web refresh TTL.
    mobile: bool = False


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds
    user: "UserBrief"
    # Set only for an impersonation session (`imp` claim on the token): the
    # super_admin actually driving it. The client uses its presence to render
    # the impersonation banner and the "terminate" control in the profile menu.
    impersonator: Optional["ImpersonatorBrief"] = None


class RefreshRequest(BaseModel):
    refresh_token: str
    # Carry the client kind through refresh so a mobile session keeps getting
    # the mobile refresh TTL on rotation (defaults to web).
    mobile: bool = False


class UserBrief(BaseModel):
    id: UUID
    username: str
    email: str
    full_name: str
    role: Role
    department_id: Optional[UUID] = None
    score: int
    can_send_manual_fcm: bool = False

    # Derived from users.telegram_user_id. Carried on the login response so the
    # client can gate an unlinked user to the link screen without a second
    # round-trip (samaradorlik-qdt.1).
    telegram_linked: bool = False

    # NULL — xodim hali dastlabki umumiy parol bilan yuribdi. Login javobida
    # ham beriladi, aks holda /users/me kelguncha «parolni o'zgartiring»
    # formasi bir lahzaga noto'g'ri ko'rinib qolardi.
    password_changed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def _derive_telegram_linked(cls, data):
        return derive_telegram_linked(data)


class ImpersonatorBrief(BaseModel):
    """The real super_admin behind an impersonated session."""

    id: UUID
    username: str
    full_name: str

    model_config = {"from_attributes": True}


class ImpersonateRequest(BaseModel):
    """Body for POST /auth/impersonate. Mobile flag mirrors LoginRequest so an
    impersonated mobile session gets the mobile refresh TTL."""

    user_id: UUID
    mobile: bool = False


class Setup2FAResponse(BaseModel):
    secret: str
    qr_uri: str


class Verify2FARequest(BaseModel):
    totp_code: str


class BootstrapLoginResponse(BaseModel):
    """Returned when rahbar/super_admin logs in before 2FA is set up.
    Client must use bootstrap_token to call /auth/2fa/setup then /auth/2fa/verify."""
    setup_2fa_required: bool = True
    bootstrap_token: str
    expires_in: int  # seconds
    user: UserBrief


class PasswordChangeRequiredResponse(BaseModel):
    """Returned when a user logs in with a temp password set by an admin.
    Client must call /auth/change-password with this token + a new password
    before any further API access."""
    must_change_password: bool = True
    password_change_token: str
    expires_in: int  # seconds
    user: UserBrief


class ChangePasswordRequest(BaseModel):
    new_password: str


class ChangeOwnPasswordRequest(BaseModel):
    """Tizimga kirgan xodimning o'z parolini almashtirishi.

    Joriy parol so'raladi: hisob yaratilganda hammaga bir xil dastlabki parol
    beriladi, ya'ni ochiq qolgan seans boshqa odam qo'liga tushsa parolni
    o'zgartirib qo'yishi mumkin edi.
    """

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class TokenPolicyOut(BaseModel):
    """Admin-readable token TTL policy. Also carries the fixed (non-editable)
    security-token lifetimes so the panel can display the full picture."""
    access_token_ttl_min: int
    refresh_token_ttl_days: int
    mobile_refresh_ttl_days: int
    updated_at: Optional[datetime] = None
    # Read-only context: short-lived security tokens stay env constants.
    bootstrap_ttl_min: int
    password_change_ttl_min: int

    model_config = {"from_attributes": True}


class TokenPolicyUpdate(BaseModel):
    # Guardrails: access token 5 min .. 24 h; refresh 1 .. 365 days.
    access_token_ttl_min: int = Field(ge=5, le=1440)
    refresh_token_ttl_days: int = Field(ge=1, le=365)
    mobile_refresh_ttl_days: int = Field(ge=1, le=365)
