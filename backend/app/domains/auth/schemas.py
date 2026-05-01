from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.shared.core.rbac import Role


class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str
    totp_code: Optional[str] = None  # required for Rahbar/SuperAdmin


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds
    user: "UserBrief"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserBrief(BaseModel):
    id: UUID
    username: str
    email: str
    full_name: str
    role: Role
    department_id: Optional[UUID] = None
    score: int
    can_send_manual_fcm: bool = False

    model_config = {"from_attributes": True}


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
