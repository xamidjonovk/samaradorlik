from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr

from app.shared.core.rbac import Role


class UserCreate(BaseModel):
    email: EmailStr
    phone: Optional[str] = None
    full_name: str
    password: str
    role: Role = Role.XODIM
    department_id: Optional[UUID] = None


class UserUpdate(BaseModel):
    phone: Optional[str] = None
    full_name: Optional[str] = None
    department_id: Optional[UUID] = None
    role: Optional[Role] = None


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
    is_active: bool
    deleted_at: Optional[datetime] = None
    totp_enabled: bool
    can_send_manual_fcm: bool = False
    created_at: datetime
    last_login_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class UserProfileOut(UserOut):
    total_tasks_done: int = 0
    total_tasks_overdue: int = 0
    total_blockers_created: int = 0
    avg_completion_hours: float = 0.0
