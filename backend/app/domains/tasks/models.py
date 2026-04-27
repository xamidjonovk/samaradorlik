"""Tasks bounded context — ORM models.

Owns the Task aggregate (Task + assignees, dependencies, comments, files,
templates) plus task_history grants. STATUS_TRANSITIONS guards every
status mutation. Cross-domain FKs (creator_id → users, department_id →
departments) live at the DB layer; resolution happens via service calls.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.session import Base


class TaskType(str, enum.Enum):
    SIMPLE = "simple"           # Oddiy
    LINKED = "linked"           # Bog'liq
    RECURRING = "recurring"     # Takrorlanuvchi
    URGENT = "urgent"           # Tezkor (≤24h)
    TEAM = "team"               # Jamoaviy (2+ assignees)


class TaskPriority(str, enum.Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class TaskStatus(str, enum.Enum):
    CREATED = "created"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    BLOCKER = "blocker"
    REVIEW = "review"
    DONE = "done"
    OVERDUE = "overdue"
    ARCHIVED = "archived"


STATUS_TRANSITIONS: dict[TaskStatus, list[TaskStatus]] = {
    TaskStatus.CREATED: [TaskStatus.ASSIGNED],
    TaskStatus.ASSIGNED: [TaskStatus.IN_PROGRESS, TaskStatus.OVERDUE],
    TaskStatus.IN_PROGRESS: [TaskStatus.BLOCKER, TaskStatus.REVIEW, TaskStatus.OVERDUE],
    TaskStatus.BLOCKER: [TaskStatus.IN_PROGRESS],
    TaskStatus.REVIEW: [TaskStatus.DONE, TaskStatus.IN_PROGRESS],
    TaskStatus.OVERDUE: [TaskStatus.IN_PROGRESS, TaskStatus.ARCHIVED],
    TaskStatus.DONE: [TaskStatus.ARCHIVED],
    TaskStatus.ARCHIVED: [],
}


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    type: Mapped[TaskType] = mapped_column(SAEnum(TaskType), nullable=False, default=TaskType.SIMPLE)
    priority: Mapped[TaskPriority] = mapped_column(SAEnum(TaskPriority), nullable=False, default=TaskPriority.MEDIUM)
    status: Mapped[TaskStatus] = mapped_column(SAEnum(TaskStatus), nullable=False, default=TaskStatus.CREATED, index=True)

    creator_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("departments.id"), index=True)

    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    deadline_paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_paused_minutes: Mapped[int] = mapped_column(Integer, default=0)

    repeat_config: Mapped[dict | None] = mapped_column(JSONB)
    parent_recurring_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id"))

    tags: Mapped[list] = mapped_column(JSONB, default=list)

    overdue_reason: Mapped[str | None] = mapped_column(Text)
    proposed_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deadline_approved: Mapped[bool] = mapped_column(Boolean, default=False)

    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    creator: Mapped["User"] = relationship("User", back_populates="created_tasks", foreign_keys=[creator_id])
    department: Mapped["Department | None"] = relationship("Department", back_populates="tasks")
    assignees: Mapped[list["TaskAssignee"]] = relationship("TaskAssignee", back_populates="task", cascade="all, delete-orphan")
    dependencies: Mapped[list["TaskDependency"]] = relationship("TaskDependency", foreign_keys="TaskDependency.task_id", cascade="all, delete-orphan")
    comments: Mapped[list["TaskComment"]] = relationship("TaskComment", back_populates="task", cascade="all, delete-orphan", order_by="TaskComment.created_at")
    files: Mapped[list["TaskFile"]] = relationship("TaskFile", back_populates="task", cascade="all, delete-orphan")
    blockers: Mapped[list["Blocker"]] = relationship("Blocker", back_populates="task")


class TaskAssignee(Base):
    __tablename__ = "task_assignees"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    is_responsible: Mapped[bool] = mapped_column(Boolean, default=False)  # Mas'ul ijrochi
    status: Mapped[TaskStatus] = mapped_column(SAEnum(TaskStatus), default=TaskStatus.ASSIGNED)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    task: Mapped["Task"] = relationship("Task", back_populates="assignees")
    user: Mapped["User"] = relationship("User", back_populates="assigned_tasks")


class TaskDependency(Base):
    __tablename__ = "task_dependencies"

    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True)
    depends_on_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id"), primary_key=True)


class TaskComment(Base):
    __tablename__ = "task_comments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    # Append-only — no update allowed.

    task: Mapped["Task"] = relationship("Task", back_populates="comments")
    user: Mapped["User"] = relationship("User")


class TaskFile(Base):
    __tablename__ = "task_files"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    minio_key: Mapped[str] = mapped_column(String(512), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    content_type: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    task: Mapped["Task"] = relationship("Task", back_populates="files")
    user: Mapped["User"] = relationship("User")


class TaskTemplate(Base):
    __tablename__ = "task_templates"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    type: Mapped[TaskType] = mapped_column(SAEnum(TaskType), default=TaskType.SIMPLE)
    priority: Mapped[TaskPriority] = mapped_column(SAEnum(TaskPriority), default=TaskPriority.MEDIUM)
    default_deadline_hours: Mapped[int] = mapped_column(Integer, default=72)
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("departments.id"))
    tags: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class GranteeType(str, enum.Enum):
    USER = "user"
    ROLE = "role"


class TaskHistoryGrant(Base):
    __tablename__ = "task_history_grants"
    __table_args__ = (
        UniqueConstraint(
            "task_id",
            "grantee_type",
            "grantee_id",
            name="uq_task_history_grants_task_grantee",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    grantee_type: Mapped[GranteeType] = mapped_column(
        SAEnum(GranteeType, name="granteetype", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    grantee_id: Mapped[str] = mapped_column(Text, nullable=False)
    granted_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    task: Mapped["Task"] = relationship("Task", foreign_keys=[task_id])
    granter: Mapped["User"] = relationship("User", foreign_keys=[granted_by])
