from datetime import date, datetime
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.shared.core.rbac import Role
from app.shared.identity import derive_telegram_linked

# Username = login credential. Lowercase ASCII letters/digits/_./-, 3..64
# chars. Email is contact-only and validated separately.
USERNAME_PATTERN = r"^[a-z0-9._-]{3,64}$"


class Gender(str, Enum):
    MALE = "male"
    FEMALE = "female"


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    email: EmailStr
    phone: Optional[str] = None
    full_name: str
    password: str
    role: Role = Role.XODIM
    department_id: Optional[UUID] = None
    level: int = Field(default=9, ge=1, le=9)
    # Admin-owned role description — REQUIRED at account creation. What this
    # person is responsible for; fed to the AI executor-selection paths.
    role_description: str = Field(min_length=1, max_length=2000)
    # Lavozim nomi — display-only, never sent to the LLM. Optional.
    job_title: Optional[str] = Field(default=None, max_length=255)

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

    @field_validator("role_description")
    @classmethod
    def _require_non_blank_role_description(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("role_description must not be blank")
        return v


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    full_name: Optional[str] = None
    department_id: Optional[UUID] = None
    role: Optional[Role] = None
    level: Optional[int] = Field(default=None, ge=1, le=9)
    # Admin-owned: may be changed, never blanked (see validator below).
    role_description: Optional[str] = Field(default=None, max_length=2000)
    # User-owned: an admin may set OR clear it. Passing an explicit null
    # clears; it stays user-owned afterwards (no ownership flip).
    role_description_self: Optional[str] = Field(default=None, max_length=2000)
    # Lavozim nomi — admin-owned, display-only, clearable with an explicit null.
    job_title: Optional[str] = Field(default=None, max_length=255)

    @field_validator("role_description")
    @classmethod
    def _no_blank_role_description(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("role_description must not be blank")
        return v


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


class ProfileSelfUpdate(BaseModel):
    """Fields a user may edit about themselves (PATCH /users/me/profile).

    Deliberately excludes role/level/department/username/is_active so a user
    can never escalate or move themselves. Avatar is set via a separate upload
    endpoint. All fields optional — only provided keys are applied.
    """
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=20)
    email: Optional[EmailStr] = None
    birth_date: Optional[date] = None
    gender: Optional[Gender] = None
    telegram: Optional[str] = Field(default=None, max_length=64)
    address_district_id: Optional[UUID] = None
    address_line: Optional[str] = Field(default=None, max_length=255)
    # User-owned role description. The admin-owned `role_description` is
    # deliberately absent — this whitelist IS the enforcement, same as for
    # role/level/department_id above.
    role_description_self: Optional[str] = Field(default=None, max_length=2000)
    # Nullable by design: an explicit null clears the quick-task preference.
    default_task_source_id: Optional[UUID] = None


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
    # NULL bo'lsa — xodim hali dastlabki parolni o'zgartirmagan. Front shu
    # asosda «parolingizni o'zgartiring» formasini ko'rsatadi.
    password_changed_at: Optional[datetime] = None

    # Self-service profile fields. birth_date/gender/telegram/address_* map
    # straight from the ORM row; avatar_url and age are computed in from_user().
    birth_date: Optional[date] = None
    age: Optional[int] = None
    gender: Optional[str] = None
    telegram: Optional[str] = None
    address_district_id: Optional[UUID] = None
    address_line: Optional[str] = None
    avatar_url: Optional[str] = None
    role_description: Optional[str] = None
    role_description_self: Optional[str] = None
    # Display-only job position. Never reaches the LLM (see models.User).
    job_title: Optional[str] = None
    default_task_source_id: Optional[UUID] = None

    # Derived from users.telegram_user_id — whether the account is bound to a
    # Telegram account. Distinct from the legacy free-text `telegram` profile
    # field above, which is contact info and says nothing about linking.
    # Only for the first-login gate decision; GET /telegram/link/status stays
    # the source of truth for the polling link screen (samaradorlik-qdt.1).
    telegram_linked: bool = False

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def _derive_telegram_linked(cls, data):
        # Derived in a validator, not in from_user(), because several call
        # sites build UserOut via model_validate() directly (admin.py:809,
        # taskflow/api.py:44) and would otherwise report False.
        return derive_telegram_linked(data)

    @classmethod
    def from_user(cls, user) -> "UserOut":
        """Build from an ORM User, computing avatar_url and age.

        avatar_url points at the API stream proxy, not a presigned MinIO URL —
        minio:9000 is internal-only and unreachable from the browser. The
        /api prefix is the Next.js rewrite that proxies to the API service.
        """
        out = cls.model_validate(user)
        if getattr(user, "avatar_key", None):
            out.avatar_url = f"/api/v1/users/{user.id}/avatar"
        if getattr(user, "birth_date", None):
            today = datetime.utcnow().date()
            bd = user.birth_date
            out.age = today.year - bd.year - (
                (today.month, today.day) < (bd.month, bd.day)
            )
        return out


class LeaderboardEntryOut(BaseModel):
    id: UUID
    full_name: str
    department_id: Optional[UUID] = None
    job_title: Optional[str] = None
    avatar_url: Optional[str] = None
    score: int = 0
    total_tasks: int = 0
    completed_tasks: int = 0
    in_progress_tasks: int = 0
    new_tasks: int = 0
    overdue_tasks: int = 0
    last_login_at: Optional[datetime] = None


class ImpersonatorOut(BaseModel):
    """Acting super_admin behind an impersonated session (mirrors
    auth.schemas.ImpersonatorBrief). Surfaced on /users/me so a page reload
    keeps the impersonation banner — cookies alone cannot be trusted for it."""

    id: UUID
    username: str
    full_name: str

    model_config = {"from_attributes": True}


class UserProfileOut(UserOut):
    total_tasks_done: int = 0
    total_tasks_overdue: int = 0
    total_blockers_created: int = 0
    avg_completion_hours: float = 0.0
    # Non-null only while this request is authenticated by an impersonation
    # token. Derived per-request from the `imp` claim, never stored.
    impersonator: Optional[ImpersonatorOut] = None


class ScoreHistoryItem(BaseModel):
    """A single score delta, for the performance-tab timeline."""
    created_at: datetime
    delta: int
    reason: str
    score_after: int

    model_config = {"from_attributes": True}


class PerformanceOut(BaseModel):
    """GET /users/me/performance — personal metrics + department comparison.

    Powers the profile "Samaradorlik" tab: KPI cards, milestone badges
    (derived client-side from these counts) and a score-history line chart.
    Department fields are null/zero when the user has no department.
    """
    # Personal metrics
    score: int
    level: int = 9
    total_tasks_assigned: int = 0
    total_tasks_done: int = 0
    total_tasks_overdue: int = 0
    total_blockers_created: int = 0
    completion_pct: float = 0.0  # 0..100, done / assigned

    # Department comparison (null when user.department_id is null)
    department_id: Optional[UUID] = None
    dept_size: int = 0
    dept_rank: Optional[int] = None          # 1 = top scorer in department
    dept_percentile: Optional[float] = None  # 0..100, higher = better standing
    dept_avg_score: float = 0.0
    dept_avg_completion_pct: float = 0.0

    # Score timeline, chronological (oldest -> newest), capped server-side.
    score_history: list[ScoreHistoryItem] = []
