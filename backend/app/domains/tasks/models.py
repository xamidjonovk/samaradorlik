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
    BigInteger,
    Boolean,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Sequence,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.session import Base


TASK_NUMBER_SEQUENCE = Sequence("task_number_seq")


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


def loaded_attr(obj, attr: str):
    """Eager-load qilingan bo'lsa qiymat, aks holda None.

    Async sessiyada yuklanmagan relationship'ga tegish `MissingGreenlet` bilan
    yiqiladi. Quyidagi xossalar `TaskOut` uchun ishlaydi va ular chaqiriladigan
    joylarning hammasi eager-load qilingani KAFOLATLANMAGAN (masalan boshqa
    domendan kelgan `Task` obyekti). Shuning uchun yuklanmagan holat xato emas,
    shunchaki `null` — ekranda ism o'rniga bo'shliq chiqadi, so'rov yiqilmaydi.
    """
    from sqlalchemy import inspect as sa_inspect

    try:
        if attr in sa_inspect(obj).unloaded:
            return None
    except Exception:  # noqa: BLE001 — inspect faqat mapped obyektda ishlaydi
        return None
    return getattr(obj, attr, None)


class TaskStatus(str, enum.Enum):
    # Canonical Task.status values per TASK_FLOW.md §2.1 + §11. BLOCKED is a
    # per-executor (TaskAssignee.status) value only — never set on Task.status;
    # task-level "blocked" is a TaskFlag, not a state. "Delayed" / "escalated"
    # are also flags, not states (see §2.2 / TaskFlagType). LOCKED is a
    # task-level dependency gate (§11): child stays LOCKED while any parent
    # task is not COMPLETED.
    CREATED = "created"
    LOCKED = "locked"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    IN_REVIEW = "in_review"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    ARCHIVED = "archived"


# TASK_FLOW.md §4 + §11 + §12: ANY non-terminal state can be cancelled by
# Rahbar / Bo'lim boshlig'i. CANCELLED is terminal (only ARCHIVED follows for
# retention). LOCKED has NO public transitions — the dependency service flips
# LOCKED → ASSIGNED automatically when the last parent reaches COMPLETED, and
# the cancel endpoint handles LOCKED → CANCELLED separately. BLOCKED is
# intentionally absent — task-level "blocked" rides on TaskFlag, not
# Task.status, so the global state machine never enters/exits it.
STATUS_TRANSITIONS: dict[TaskStatus, list[TaskStatus]] = {
    TaskStatus.CREATED: [TaskStatus.ASSIGNED, TaskStatus.CANCELLED],
    TaskStatus.LOCKED: [],
    TaskStatus.ASSIGNED: [TaskStatus.IN_PROGRESS, TaskStatus.CANCELLED],
    TaskStatus.IN_PROGRESS: [TaskStatus.IN_REVIEW, TaskStatus.CANCELLED],
    TaskStatus.IN_REVIEW: [TaskStatus.COMPLETED, TaskStatus.IN_PROGRESS, TaskStatus.CANCELLED],
    TaskStatus.COMPLETED: [TaskStatus.ARCHIVED],
    TaskStatus.CANCELLED: [TaskStatus.ARCHIVED],
    TaskStatus.ARCHIVED: [],
}


class EffortRange(str, enum.Enum):
    """Executor's effort estimate bucket — samaradorlik-hpj (EW-1).

    Captured by the review wizard at assignment. The watchdog only ever needs
    the pessimistic end of each bucket, so EFFORT_UPPER_BOUND_HOURS maps each
    member to its upper bound in hours. `>1 week` has no true upper bound —
    it is clamped to 2 weeks so the slack math stays finite (a task whose
    estimate exceeds that is already an impossible plan by any deadline).
    """
    LT_1H = "<1h"
    H1_4 = "1-4h"
    D1 = "1 day"
    D2_3 = "2-3 days"
    D4_7 = "4-7 days"
    GT_1W = ">1 week"


EFFORT_UPPER_BOUND_HOURS: dict["EffortRange", float] = {
    EffortRange.LT_1H: 1,
    EffortRange.H1_4: 4,
    EffortRange.D1: 24,
    EffortRange.D2_3: 72,
    EffortRange.D4_7: 168,
    EffortRange.GT_1W: 336,
}


def effort_upper_bound_hours(estimate: "EffortRange | None") -> float | None:
    """Pessimistic hours for an estimate bucket; None when unset."""
    if estimate is None:
        return None
    return EFFORT_UPPER_BOUND_HOURS[estimate]


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    number: Mapped[int] = mapped_column(
        BigInteger,
        TASK_NUMBER_SEQUENCE,
        server_default=TASK_NUMBER_SEQUENCE.next_value(),
        nullable=False,
        unique=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    type: Mapped[TaskType] = mapped_column(SAEnum(TaskType), nullable=False, default=TaskType.SIMPLE)
    priority: Mapped[TaskPriority] = mapped_column(SAEnum(TaskPriority), nullable=False, default=TaskPriority.MEDIUM)
    status: Mapped[TaskStatus] = mapped_column(SAEnum(TaskStatus), nullable=False, default=TaskStatus.CREATED, index=True)

    creator_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("departments.id"), index=True)
    # Admin-maintained origin catalogue (task_sources). Always optional — the
    # create form offers it as a nullable dropdown.
    source_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("task_sources.id"), index=True)

    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    deadline_paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    total_paused_minutes: Mapped[int] = mapped_column(Integer, default=0)
    # Telegram orqali muvaffaqiyatli yetkazilgan task xabarlari soni. U faqat
    # Telegram API `sendMessage` muvaffaqiyatidan keyin oshiriladi.
    telegram_delivery_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    repeat_config: Mapped[dict | None] = mapped_column(JSONB)
    parent_recurring_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id"))
    # projects-rl1p: hierarchical creator-chain. Sub-task inherits scope and
    # delegation; root task has parent_task_id IS NULL.
    parent_task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tasks.id", ondelete="CASCADE"),
        index=True,
    )

    tags: Mapped[list] = mapped_column(JSONB, default=list)

    overdue_reason: Mapped[str | None] = mapped_column(Text)
    proposed_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deadline_approved: Mapped[bool] = mapped_column(Boolean, default=False)

    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # task-flow review gate: when a creation path (V-office, AI worker, recurring,
    # reassign, etc.) tries to assign users outside the assigner's TaskFlowRule,
    # the task is still created with the ALLOWED subset and flagged here for a
    # REVIEWER (in the creator's dept subtree) to fix. review_reason holds the
    # rejected-assignee ids + why. See taskflow.service.flag_task_for_review.
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    review_reason: Mapped[str | None] = mapped_column(Text)

    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    cancellation_reason: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    creator: Mapped["User"] = relationship("User", back_populates="created_tasks", foreign_keys=[creator_id])

    # ── Ko'rsatish uchun (TaskOut `from_attributes` orqali o'qiydi) ────────
    # Har bir ekranda «kim berdi» ko'rinishi kerak. Xossa qilib qo'yilgani
    # uchun `TaskOut.model_validate(task)` ning HAMMA chaqiruv joyi buni
    # avtomatik oladi — sakkizta joyni qo'lda tuzatish shart emas.
    @property
    def creator_name(self) -> str | None:
        creator = loaded_attr(self, "creator")
        return getattr(creator, "full_name", None) if creator else None

    @property
    def creator_job_title(self) -> str | None:
        creator = loaded_attr(self, "creator")
        return getattr(creator, "job_title", None) if creator else None

    @property
    def creator_department_name(self) -> str | None:
        creator = loaded_attr(self, "creator")
        if creator is None:
            return None
        dept = loaded_attr(creator, "department")
        return getattr(dept, "name", None) if dept else None
    department: Mapped["Department | None"] = relationship("Department", back_populates="tasks")
    # lazy="selectin" so every `select(Task)` path (API, celery workers,
    # analytics) has the name available without touching _load_task_query.
    source: Mapped["TaskSource | None"] = relationship("TaskSource", lazy="selectin")
    assignees: Mapped[list["TaskAssignee"]] = relationship("TaskAssignee", back_populates="task", cascade="all, delete-orphan")
    supervisors: Mapped[list["TaskSupervisor"]] = relationship("TaskSupervisor", back_populates="task", cascade="all, delete-orphan")
    dependencies: Mapped[list["TaskDependency"]] = relationship("TaskDependency", foreign_keys="TaskDependency.task_id", cascade="all, delete-orphan")
    comments: Mapped[list["TaskComment"]] = relationship("TaskComment", back_populates="task", cascade="all, delete-orphan", order_by="TaskComment.created_at")
    files: Mapped[list["TaskFile"]] = relationship("TaskFile", back_populates="task", cascade="all, delete-orphan")
    responses: Mapped[list["TaskResponse"]] = relationship(
        "TaskResponse",
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="TaskResponse.created_at",
    )
    blockers: Mapped[list["Blocker"]] = relationship(
        "Blocker", back_populates="task", foreign_keys="Blocker.task_id"
    )
    flags: Mapped[list["TaskFlag"]] = relationship("TaskFlag", back_populates="task", cascade="all, delete-orphan")
    approvals: Mapped[list["TaskApproval"]] = relationship("TaskApproval", back_populates="task", cascade="all, delete-orphan")
    form_fields: Mapped[list["TaskFormField"]] = relationship(
        "TaskFormField",
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="TaskFormField.order",
    )
    parent_task: Mapped["Task | None"] = relationship(
        "Task",
        remote_side="Task.id",
        foreign_keys=[parent_task_id],
        back_populates="child_tasks",
    )
    child_tasks: Mapped[list["Task"]] = relationship(
        "Task",
        foreign_keys=[parent_task_id],
        back_populates="parent_task",
        cascade="all, delete-orphan",
    )

    @property
    def source_name(self) -> str | None:
        """Flat name for TaskOut, read straight off __dict__.

        Never touches the descriptor, so an instance whose `source` was not
        eager-loaded (e.g. freshly constructed, pre-flush) yields None instead
        of raising MissingGreenlet inside async serialization.
        """
        source = self.__dict__.get("source")
        return source.name if source is not None else None


class TaskAssignee(Base):
    __tablename__ = "task_assignees"
    __table_args__ = (
        # Partial index backing the review-watchdog's "unreviewed" scan
        # (samaradorlik-hpj EW-1). Distinct from the plain ix_task_assignees_task_id.
        Index("ix_task_assignees_unreviewed", "task_id", postgresql_where=text("reviewed_at IS NULL")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    is_responsible: Mapped[bool] = mapped_column(Boolean, default=False)  # Mas'ul ijrochi
    status: Mapped[TaskStatus] = mapped_column(SAEnum(TaskStatus), default=TaskStatus.ASSIGNED)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    # samaradorlik-hpj (EW-1): review-wizard capture. The estimate is
    # per-executor — two assignees on the same task may size it differently,
    # so the watchdog evaluates each assignee row independently.
    # reviewed_at IS NULL → wizard not completed → re-nag pass picks it up.
    effort_estimate: Mapped["EffortRange | None"] = mapped_column(
        SAEnum(EffortRange, name="effortrange", values_callable=lambda e: [m.value for m in e]),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    priority_ack: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    deadline_ack: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    task: Mapped["Task"] = relationship("Task", back_populates="assignees")
    user: Mapped["User"] = relationship("User", back_populates="assigned_tasks")


class TaskDependency(Base):
    __tablename__ = "task_dependencies"

    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True)
    depends_on_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id"), primary_key=True)


class TaskSupervisor(Base):
    """Ixtiyoriy nazoratchi. Jadval bo'sh bo'lsa eski tizim xulqi o'zgarmaydi."""
    __tablename__ = "task_supervisors"
    __table_args__ = (UniqueConstraint("task_id", "user_id", name="uq_task_supervisor"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    task: Mapped["Task"] = relationship("Task", back_populates="supervisors")
    user: Mapped["User"] = relationship("User")


class TaskComment(Base):
    __tablename__ = "task_comments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    # projects-lpsi: edit/delete allowed only to author within EDIT_WINDOW
    # (see api._COMMENT_EDIT_WINDOW). edited_at distinguishes a touched
    # comment from a fresh one in the UI; null = never edited.
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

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
    # projects-q7t9.1: optional grouping FK — files attached as part of a
    # TaskResponse share the same response_id; standalone uploads keep NULL.
    response_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("task_responses.id", ondelete="SET NULL"),
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    task: Mapped["Task"] = relationship("Task", back_populates="files")
    user: Mapped["User"] = relationship("User")
    response: Mapped["TaskResponse | None"] = relationship(
        "TaskResponse", back_populates="files", foreign_keys=[response_id]
    )


class RelevanceVerdict(str, enum.Enum):
    """Gemini relevance verdict for a TaskResponse — samaradorlik-6fo."""
    RELEVANT = "relevant"
    IRRELEVANT = "irrelevant"


class RelevanceStatus(str, enum.Enum):
    """Lifecycle of the async relevance analysis — samaradorlik-6fo."""
    PENDING = "pending"
    DONE = "done"
    FAILED = "failed"


class TaskResponse(Base):
    """Executor's work submission while task is IN_PROGRESS — projects-q7t9.1.

    Replaces the prior pattern of stuffing comment + attachment_ids into the
    IN_REVIEW status transition. Status transitions stay payload-free; the
    response is its own resource that the creator chain reads when reviewing.
    """
    __tablename__ = "task_responses"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False,
    )
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, nullable=False,
    )

    # Gemini relevance analysis (async, non-blocking) — samaradorlik-6fo.
    relevance_score: Mapped[int | None] = mapped_column(Integer)  # 0–100
    relevance_verdict: Mapped[RelevanceVerdict | None] = mapped_column(
        SAEnum(RelevanceVerdict, name="relevanceverdict",
               values_callable=lambda e: [m.value for m in e]),
    )
    relevance_reasoning: Mapped[str | None] = mapped_column(Text)
    relevance_status: Mapped[RelevanceStatus] = mapped_column(
        SAEnum(RelevanceStatus, name="relevancestatus",
               values_callable=lambda e: [m.value for m in e]),
        default=RelevanceStatus.PENDING, nullable=False,
    )
    analyzed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    task: Mapped["Task"] = relationship("Task", back_populates="responses")
    author: Mapped["User"] = relationship("User")
    files: Mapped[list["TaskFile"]] = relationship(
        "TaskFile",
        back_populates="response",
        foreign_keys="TaskFile.response_id",
        order_by="TaskFile.created_at",
    )
    form_field_values: Mapped[list["TaskFormFieldValue"]] = relationship(
        "TaskFormFieldValue",
        back_populates="response",
        cascade="all, delete-orphan",
    )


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


class TaskFlagType(str, enum.Enum):
    """Sub-state flags per TASK_FLOW.md §2.2. Non-blocking, combine with TaskStatus."""
    DELAYED = "delayed"
    BLOCKED = "blocked"
    ESCALATED = "escalated"
    IRRELEVANT_RESPONSE = "irrelevant_response"
    # samaradorlik-hpj (EW-1): raised by estimate_watchdog when a not-yet-started
    # task's remaining time no longer covers the executor's effort estimate.
    AT_RISK_UNSTARTED = "at_risk_unstarted"


class TaskFlag(Base):
    """Active + historical sub-state flags on a Task. resolved_at IS NULL → active."""
    __tablename__ = "task_flags"
    __table_args__ = (
        # At most one ACTIVE flag of a given type per task (resolved_at IS NULL).
        # Historical (resolved) flags for the same (task, flag_type) are exempt.
        Index(
            "uq_task_flags_active", "task_id", "flag_type",
            unique=True, postgresql_where=text("resolved_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    flag_type: Mapped[TaskFlagType] = mapped_column(
        SAEnum(TaskFlagType, name="taskflagtype", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        index=True,
    )
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    set_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    reason: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    flag_metadata: Mapped[dict | None] = mapped_column("metadata", JSONB)

    task: Mapped["Task"] = relationship("Task", back_populates="flags")


class TaskApprovalDecision(str, enum.Enum):
    """Per-row approval state. STALE = round superseded by a reject + resubmit."""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    STALE = "stale"


class TaskApproval(Base):
    """Multi-level approval row per TASK_FLOW.md §9.

    One row per (task, round, level). round increments on each rejection
    cycle so historical decisions are preserved. The first PENDING row in
    the active round (lowest level) is the next approver.
    """
    __tablename__ = "task_approvals"
    __table_args__ = (
        UniqueConstraint("task_id", "round", "level", name="uq_task_approval_round_level"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    approver_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    level: Mapped[int] = mapped_column(Integer, nullable=False)
    round: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    decision: Mapped[TaskApprovalDecision] = mapped_column(
        SAEnum(
            TaskApprovalDecision,
            name="taskapprovaldecision",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=TaskApprovalDecision.PENDING,
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    task: Mapped["Task"] = relationship("Task", back_populates="approvals")


class ExecutorRemovalRequestStatus(str, enum.Enum):
    """Lifecycle of a TASK_FLOW.md §8 removal request."""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class ExecutorRemovalRequest(Base):
    """Spec §8: an executor cannot reject directly — they request removal.

    Creator approves → TaskAssignee row deleted, global state recomputed.
    Reject keeps the assignment intact. At most one PENDING request per
    (task, executor); enforced by partial unique index.
    """
    __tablename__ = "executor_removal_requests"
    __table_args__ = (
        Index(
            "uq_executor_removal_one_pending", "task_id", "executor_id",
            unique=True,
            postgresql_where=text("status = 'pending'::executorremovalrequeststatus"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    executor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ExecutorRemovalRequestStatus] = mapped_column(
        SAEnum(
            ExecutorRemovalRequestStatus,
            name="executorremovalrequeststatus",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=ExecutorRemovalRequestStatus.PENDING,
        index=True,
    )
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, nullable=False
    )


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


class TaskHistoryGlobalGrant(Base):
    """projects-g8yb: system-wide grant — the grantee (user or role) can read
    the history of ANY task. Separate from per-task TaskHistoryGrant so the
    two surfaces don't collide on the unique constraint, and so the admin
    panel can manage global access without touching per-task overrides.
    """
    __tablename__ = "task_history_global_grants"
    __table_args__ = (
        UniqueConstraint(
            "grantee_type",
            "grantee_id",
            name="uq_task_history_global_grants_grantee",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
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

    granter: Mapped["User"] = relationship("User", foreign_keys=[granted_by])


# ---------------------------------------------------------------------------
# Task form fields — samaradorlik-3vu
# ---------------------------------------------------------------------------


class TaskFormFieldType(str, enum.Enum):
    NUMBER = "number"
    FILE = "file"


class TaskFormField(Base):
    """Structured input field attached to a task.

    Executors must supply a value for every required field when submitting
    a TaskResponse. NUMBER fields accept a numeric value; FILE fields
    require a TaskFile already uploaded to the task.
    """
    __tablename__ = "task_form_fields"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    field_type: Mapped[TaskFormFieldType] = mapped_column(
        SAEnum(TaskFormFieldType, name="taskformfieldtype", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Optional sample file — pre-uploaded to MinIO via the staging endpoint.
    # Only meaningful for FILE-type fields; nullable for NUMBER fields.
    sample_file_minio_key: Mapped[str | None] = mapped_column(String(512))
    sample_file_name: Mapped[str | None] = mapped_column(String(255))
    instructions: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    task: Mapped["Task"] = relationship("Task", back_populates="form_fields")
    values: Mapped[list["TaskFormFieldValue"]] = relationship(
        "TaskFormFieldValue", back_populates="field", cascade="all, delete-orphan"
    )


class TaskFormFieldValue(Base):
    """Executor's answer to a single TaskFormField, linked to their TaskResponse."""
    __tablename__ = "task_form_field_values"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    field_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("task_form_fields.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    response_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("task_responses.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    # Exactly one of number_value / file_id is populated depending on field_type.
    number_value: Mapped[float | None] = mapped_column(Numeric)
    file_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("task_files.id")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    field: Mapped["TaskFormField"] = relationship("TaskFormField", back_populates="values")
    response: Mapped["TaskResponse"] = relationship("TaskResponse", back_populates="form_field_values")
    file: Mapped["TaskFile | None"] = relationship("TaskFile")
