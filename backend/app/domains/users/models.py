"""Users bounded context — ORM models.

Owns the user account row, its push devices, and the per-user score history.
ScoreHistory lives here (not tasks) because the meaningful aggregate is the
user's running score; the task FK is just provenance for an individual delta.
"""
import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.core.rbac import Role
from app.shared.db.session import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        # pg_trgm GIN index backing fuzzy full_name search/autocomplete.
        Index(
            "ix_users_full_name_trgm", "full_name",
            postgresql_using="gin",
            postgresql_ops={"full_name": "gin_trgm_ops"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Login credential. Lowercase ascii letters/digits/_./- (validated at the
    # API edge). Email is contact-only and no longer used to authenticate.
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)

    # Self-service profile fields (user-editable via /users/me/profile).
    # avatar_key: MinIO object key in MINIO_BUCKET; URL is presigned on read.
    avatar_key: Mapped[str | None] = mapped_column(String(255))
    # Store DOB, derive age on read so it never goes stale.
    birth_date: Mapped[date | None] = mapped_column(Date)
    # 'male' | 'female' (CHECK constraint in DB; validated via Gender enum at edge)
    gender: Mapped[str | None] = mapped_column(String(10))
    telegram: Mapped[str | None] = mapped_column(String(64))
    # samaradorlik-47k: numeric Telegram account id, bound by the linking
    # handshake (telegram_link). Distinct from `telegram` above, which is a
    # free-text @handle typed into the profile and never verified.
    telegram_user_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, index=True)
    # Structured address: district FK (Toshkent viloyati tumanlar) + free street line.
    address_district_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("districts.id", ondelete="SET NULL"), index=True
    )
    address_line: Mapped[str | None] = mapped_column(String(255))
    # Optional default preselected by the quick task composer.  It is only a
    # preference: a source can be retired without deleting the user's profile.
    default_task_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("task_sources.id", ondelete="SET NULL"),
        index=True,
    )

    # Role descriptions — what this person is responsible for. Fed to the AI
    # executor-selection paths (VO Gemini prompt + _resolve_assignees).
    # Ownership is the column identity, not a flag:
    #   role_description      — written by an admin, admin-editable only.
    #   role_description_self — written by the user; user AND admin may edit or
    #                           clear it, and it stays user-owned after an
    #                           admin edit (no ownership flip).
    # Nullable so pre-existing rows stay valid; required-on-create applies to
    # new accounts only.
    role_description: Mapped[str | None] = mapped_column(Text)
    role_description_self: Mapped[str | None] = mapped_column(Text)

    # Lavozim nomi — display-only job position (e.g. "Bosh mutaxassis"), set by
    # an admin. Deliberately NOT part of any AI prompt or assignee-matching
    # query: unlike role_description above it is never fed to the LLM, so it
    # cannot be used as a prompt-injection surface. Shown in the UI only.
    job_title: Mapped[str | None] = mapped_column(String(255))

    role: Mapped[Role] = mapped_column(SAEnum(Role), nullable=False, default=Role.XODIM)
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("departments.id"), index=True)

    # Reporting line WITHIN a department. NULL = reports to nobody inside the
    # dept, i.e. renders as a department-level head. Multiple heads per dept are
    # expressed as multiple members with manager_id IS NULL. Independent of
    # Department.head_id, which stays role-derived via users/head_sync.py.
    manager_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    score: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    # Seniority level 1=highest .. 9=lowest. Used to group users in admin lists
    # and break ties when ranking by department.
    level: Mapped[int] = mapped_column(Integer, default=9, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Set to true when an admin resets the password to a temp value. While true,
    # the user is forced through /auth/change-password on next login (see
    # auth.deps.get_current_user gate) and cannot reach normal endpoints.
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # 2FA (mandatory for Rahbar / SuperAdmin)
    totp_secret: Mapped[str | None] = mapped_column(String(32))
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

    # FCM push token (latest)
    fcm_token: Mapped[str | None] = mapped_column(String(512))

    # Grants access to manual FCM broadcast panel (projects-3w0)
    can_send_manual_fcm: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # TASK_FLOW.md §10 — repeat-offender penalty. While true, no new assignments
    # may be created or added (enforced in tasks.api). Cleared via the admin
    # POST /admin/users/{id}/unlock-assignments endpoint.
    assignment_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    locked_reason: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # NULL = xodim hali dastlabki (hammaga bir xil berilgan) parol bilan yuribdi.
    # Hisob yaratilganda to'ldirilmaydi; faqat parol haqiqatan o'zgartirilganda
    # yoziladi (`auth/api.change_password` va `auth/api.change_own_password`).
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    department: Mapped["Department"] = relationship("Department", back_populates="members", foreign_keys=[department_id])
    default_task_source: Mapped["TaskSource | None"] = relationship("TaskSource")
    assigned_tasks: Mapped[list["TaskAssignee"]] = relationship("TaskAssignee", back_populates="user")
    created_tasks: Mapped[list["Task"]] = relationship("Task", back_populates="creator", foreign_keys="Task.creator_id")
    notifications: Mapped[list["Notification"]] = relationship("Notification", back_populates="user")
    score_history: Mapped[list["ScoreHistory"]] = relationship("ScoreHistory", back_populates="user")
    devices: Mapped[list["UserDevice"]] = relationship("UserDevice", back_populates="user")

    def __repr__(self) -> str:
        return f"<User {self.username} [{self.role}]>"


class UserDevice(Base):
    """Track user devices for push notifications."""
    __tablename__ = "user_devices"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    fcm_token: Mapped[str] = mapped_column(String(512), nullable=False)
    device_type: Mapped[str] = mapped_column(String(20), nullable=False)  # web, ios, android
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    user: Mapped["User"] = relationship("User", back_populates="devices")


class ScoreHistory(Base):
    __tablename__ = "score_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"))

    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    score_after: Mapped[int] = mapped_column(Integer, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    user: Mapped["User"] = relationship("User", back_populates="score_history")
    task: Mapped["Task | None"] = relationship("Task")
