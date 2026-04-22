from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional
from uuid import UUID
from app.core.rbac import Role


class LoginRequest(BaseModel):
    email: EmailStr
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
