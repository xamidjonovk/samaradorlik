from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.shared.core.rbac import Role

# Username = login credential. Lowercase ASCII letters/digits/_./-, 3..64
# chars. Email is contact-only and validated separately.
USERNAME_PATTERN = r"^[a-z0-9._-]{3,64}$"


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    email: EmailStr
    phone: Optional[str] = None
    full_name: str
    password: str
    role: Role = Role.XODIM
    department_id: Optional[UUID] = None
    level: int = Field(default=9, ge=1, le=9)

    @field_validator("username")
    @classmethod
    def _normalize_username(cls, v: str) -> str:
        import re

        v = v.strip().lower()
        if not re.match(USERNAME_PATTERN, v):
            raise ValueError(
                "username must be 3-64 chars: lowercase letters, digits, '.', '_', '-'"
            )
        return v


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    full_name: Optional[str] = None
    department_id: Optional[UUID] = None
    role: Optional[Role] = None
    level: Optional[int] = Field(default=None, ge=1, le=9)


class UserActiveUpdate(BaseModel):
    is_active: bool


class UserRoleUpdate(BaseModel):
    role: Role


class UserManualFcmPermissionUpdate(BaseModel):
    can_send_manual_fcm: bool


class UserFcmTokenUpdate(BaseModel):
    fcm_token: str
    device_type: str  # web | ios | android


class AdminResetPasswordRequest(BaseModel):
    # Optional — when omitted, server generates a secure temp password and
    # returns it once in the response. Min 8 to keep a floor on weak admin input.
    temp_password: Optional[str] = Field(default=None, min_length=8, max_length=128)


class AdminResetPasswordResponse(BaseModel):
    user_id: UUID
    temp_password: str  # echoed once — admin must deliver out-of-band
    must_change_password: bool = True


class ChangePasswordRequest(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: UUID
    username: str
    email: str
    phone: Optional[str] = None
    full_name: str
    role: Role
    department_id: Optional[UUID] = None
    score: int
    level: int = 9
    is_active: bool
    deleted_at: Optional[datetime] = None
    totp_enabled: bool
    must_change_password: bool = False
    can_send_manual_fcm: bool = False
    assignment_locked: bool = False
    locked_at: Optional[datetime] = None
    locked_reason: Optional[str] = None
    created_at: datetime
    last_login_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class UserProfileOut(UserOut):
    total_tasks_done: int = 0
    total_tasks_overdue: int = 0
    total_blockers_created: int = 0
    avg_completion_hours: float = 0.0
