from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.shared.core.rbac import Role


class UserCreate(BaseModel):
    email: EmailStr
    phone: Optional[str] = None
    full_name: str
    password: str
    role: Role = Role.XODIM
    department_id: Optional[UUID] = None
    level: int = Field(default=9, ge=1, le=9)


class UserUpdate(BaseModel):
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


class UserOut(BaseModel):
    id: UUID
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
