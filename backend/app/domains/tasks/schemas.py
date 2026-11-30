from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.domains.recurrences.schemas import TaskRecurrenceInline  # noqa: F401 — re-exported for convenience
from app.domains.tasks.models import (
    EffortRange,
    ExecutorRemovalRequestStatus,
    GranteeType,
    TaskApprovalDecision,
    TaskFlagType,
    TaskFormFieldType,
    TaskPriority,
    TaskStatus,
    TaskType,
)


URGENT_MAX_DEADLINE_HOURS = 24


class TaskFormFieldCreate(BaseModel):
    """Definition of a single structured form field attached to a new task.

    FILE fields may carry sample_file_minio_key/sample_file_name pointing to a
    file pre-uploaded via POST /tasks/form-fields/upload-sample. NUMBER fields
    accept those keys too but they are meaningless and ignored at runtime.
    """
    field_type: TaskFormFieldType
    label: str = Field(..., min_length=1, max_length=255)
    order: int = 0
    required: bool = True
    sample_file_minio_key: Optional[str] = Field(None, max_length=512)
    sample_file_name: Optional[str] = Field(None, max_length=255)
    instructions: Optional[str] = None


class TaskFormFieldOut(BaseModel):
    id: UUID
    task_id: UUID
    field_type: TaskFormFieldType
    label: str
    order: int
    required: bool
    sample_file_minio_key: Optional[str] = None
    sample_file_name: Optional[str] = None
    instructions: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TaskCreate(BaseModel):
    title: str
    description: Optional[str] = None
    type: TaskType = TaskType.SIMPLE
    priority: TaskPriority = TaskPriority.MEDIUM
    assignee_ids: List[UUID]
    supervisor_ids: List[UUID] = []
    responsible_assignee_id: Optional[UUID] = None
    department_id: Optional[UUID] = None
    # Optional origin picked from the admin-maintained task_sources catalogue.
    source_id: Optional[UUID] = None
    deadline: Optional[datetime] = None
    tags: List[str] = []
    depends_on_ids: List[UUID] = []
    template_id: Optional[UUID] = None
    repeat_config: Optional[dict] = None
    # projects-rl1p: when set, this task is a sub-task. Creator must be an
    # assignee on the parent task; deadline must be ≤ parent.deadline.
    parent_task_id: Optional[UUID] = None
    # samaradorlik-5ti.3: optional recurrence config for atomic creation.
    # When provided, type is auto-set to RECURRING and a TaskRecurrence is
    # created in the same DB transaction.
    recurrence: Optional[TaskRecurrenceInline] = None
    # samaradorlik-3vu.2: optional structured form fields created atomically
    # with the task in the same DB transaction.
    form_fields: Optional[List[TaskFormFieldCreate]] = None

    @field_validator("assignee_ids")
    @classmethod
    def at_least_one_assignee(cls, v):
        if not v:
            raise ValueError("At least one assignee required")
        return v

    @model_validator(mode="after")
    def _validate_urgent_deadline(self):
        # When a recurrence config is supplied, force type=RECURRING.
        if self.recurrence is not None:
            self.type = TaskType.RECURRING

        if self.type == TaskType.URGENT and self.deadline is not None:
            now = datetime.now(timezone.utc)
            dl = self.deadline if self.deadline.tzinfo else self.deadline.replace(tzinfo=timezone.utc)
            if dl <= now:
                raise ValueError("Tezkor deadline must be in the future")
            if dl - now > timedelta(hours=URGENT_MAX_DEADLINE_HOURS):
                raise ValueError(f"Tezkor deadline must be ≤ {URGENT_MAX_DEADLINE_HOURS}h from now")
        return self


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[TaskPriority] = None
    deadline: Optional[datetime] = None
    tags: Optional[List[str]] = None
    overdue_reason: Optional[str] = None


class TaskStatusUpdate(BaseModel):
    status: TaskStatus
    overdue_reason: Optional[str] = None
    proposed_deadline: Optional[datetime] = None


class TaskFileOut(BaseModel):
    id: UUID
    task_id: UUID
    user_id: UUID
    filename: str
    size_bytes: int
    content_type: Optional[str] = None
    response_id: Optional[UUID] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# projects-q7t9.1: executor's work submission while task is IN_PROGRESS.


class FieldValueCreate(BaseModel):
    """Executor's answer to a single structured form field.

    Exactly one of number_value / file_id should be set, matching the
    field's field_type. The API layer enforces this at submission time.
    """
    field_id: UUID
    number_value: Optional[float] = None
    file_id: Optional[UUID] = None


class TaskResponseCreate(BaseModel):
    comment: Optional[str] = Field(None, max_length=4000)
    attachment_ids: List[UUID] = []
    # samaradorlik-3vu.3: structured form field answers. Required when the
    # task has required form fields; ignored when the task has none.
    field_values: Optional[List[FieldValueCreate]] = None

    @model_validator(mode="after")
    def _at_least_one(self):
        if not self.comment and not self.attachment_ids and not self.field_values:
            raise ValueError("Response must include comment, at least one attachment, or field values")
        return self


class AuthorRef(BaseModel):
    """Embedded {id, full_name} for response authors — projects-3f0g.

    Lets descendant-response consumers render the author without joining
    the root task's assignees (which won't include sub-task executors)."""
    id: UUID
    full_name: str

    model_config = {"from_attributes": True}


class TaskResponseOut(BaseModel):
    id: UUID
    task_id: UUID
    author_id: UUID
    author: AuthorRef
    comment: Optional[str] = None
    created_at: datetime
    files: List[TaskFileOut] = []

    # samaradorlik-6fo: Gemini relevance analysis (async, may still be pending).
    relevance_score: Optional[int] = None
    relevance_verdict: Optional[str] = None
    relevance_reasoning: Optional[str] = None
    relevance_status: str = "pending"
    analyzed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# projects-2jnn.1: free-form thread between executors and creator chain.
# projects-lpsi: edit/delete by author within a short window (see api).
class TaskCommentCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000)


class TaskCommentUpdate(BaseModel):
    content: str = Field(..., min_length=1, max_length=4000)


class TaskCommentOut(BaseModel):
    id: UUID
    task_id: UUID
    user_id: UUID
    author: AuthorRef
    content: str
    created_at: datetime
    edited_at: datetime | None = None

    model_config = {"from_attributes": True}


class TaskCommentListOut(BaseModel):
    total: int
    page: int
    page_size: int
    data: List[TaskCommentOut]


# Spec §5: per-executor state — narrower than full TaskStatus.
_PER_EXECUTOR_ALLOWED = {
    TaskStatus.ASSIGNED,
    TaskStatus.IN_PROGRESS,
    TaskStatus.BLOCKED,
    TaskStatus.COMPLETED,
}


class AssigneeStatusUpdate(BaseModel):
    status: TaskStatus

    @field_validator("status")
    @classmethod
    def _per_executor_only(cls, v):
        if v not in _PER_EXECUTOR_ALLOWED:
            raise ValueError(
                f"Per-executor status must be one of {sorted(s.value for s in _PER_EXECUTOR_ALLOWED)}"
            )
        return v


class TaskCancelRequest(BaseModel):
    """Body for POST /tasks/{id}/cancel — TASK_FLOW.md §4 + §12."""
    reason: str = Field(..., min_length=3, max_length=2000)


class TaskCascadePreviewItem(BaseModel):
    """One non-terminal descendant that would auto-cancel — TASK_FLOW.md §11."""
    id: UUID
    title: str
    status: TaskStatus

    model_config = {"from_attributes": True}


class TaskApprovalAction(BaseModel):
    """Body for POST /tasks/{id}/approve and /reject — TASK_FLOW.md §9."""
    reason: Optional[str] = Field(None, max_length=2000)


class TaskApprovalOut(BaseModel):
    id: UUID
    approver_id: UUID
    # Resolved approver display name so clients render a name instead of a
    # UUID prefix. The approver is often the creator (not in the assignee
    # list), so the client can't look this up locally. Optional to tolerate a
    # missing/deleted user row.
    approver_name: Optional[str] = None
    level: int
    round: int
    decision: TaskApprovalDecision
    decided_at: Optional[datetime] = None
    reason: Optional[str] = None

    model_config = {"from_attributes": True}


def _dept_name(user) -> Optional[str]:
    """Xodimning bo'lim nomi — yuklanmagan bo'lsa `None`.

    `User.department` lazy relationship; async sessiyada yuklanmagan holda
    tegilsa `MissingGreenlet` bilan yiqiladi. Ro'yxat endpointlari uni
    eager-load qiladi, lekin har bir chaqiruv joyi shunday deb kafolat
    berolmaydi — shu sababli tekshiruv bilan o'qiladi.
    """
    if user is None:
        return None
    from app.domains.tasks.models import loaded_attr

    dept = loaded_attr(user, "department")
    return getattr(dept, "name", None) if dept else None


class AssigneeOut(BaseModel):
    user_id: UUID
    full_name: str
    email: str
    is_responsible: bool
    status: TaskStatus
    # Kim ekanini bir qarashda bilish uchun: «Xizmatlar bo'limidagi
    # QA boshlig'i». Ilgari faqat ism bor edi va ekranda ijrochi qaysi
    # bo'limdan ekani ko'rinmasdi.
    job_title: Optional[str] = None
    department_name: Optional[str] = None
    # Stream-proxy URL, same shape UserOut.from_user builds. None when the
    # user never uploaded an avatar — the UI falls back to initials.
    avatar_url: Optional[str] = None
    completed_at: Optional[datetime] = None
    # samaradorlik-hpj: review-wizard state. reviewed_at is the "wizard done"
    # marker the re-nag pass keys off; the UI opens the wizard while it is null.
    effort_estimate: Optional[EffortRange] = None
    reviewed_at: Optional[datetime] = None
    priority_ack: bool = False
    deadline_ack: bool = False
    # Populated by the API layer from notification_send_log for the latest
    # task.assigned send to this user. None until decoration runs.
    notification_outcome: Optional[str] = None
    notification_at: Optional[datetime] = None
    notification_skip_reason: Optional[str] = None

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def _flatten_user(cls, data: Any) -> Any:
        # Handle ORM TaskAssignee objects — pull full_name/email from .user relationship
        if hasattr(data, "user_id") and hasattr(data, "user"):
            user = data.user
            return {
                "user_id": data.user_id,
                "full_name": user.full_name if user else "",
                "email": user.email if user else "",
                "job_title": getattr(user, "job_title", None) if user else None,
                "department_name": _dept_name(user),
                "avatar_url": (
                    f"/api/v1/users/{data.user_id}/avatar"
                    if user is not None and getattr(user, "avatar_key", None)
                    else None
                ),
                "is_responsible": data.is_responsible,
                "status": data.status,
                "completed_at": data.completed_at,
                "effort_estimate": data.effort_estimate,
                "reviewed_at": data.reviewed_at,
                "priority_ack": data.priority_ack,
                "deadline_ack": data.deadline_ack,
            }
        return data


class WorkloadWarning(BaseModel):
    user_id: UUID
    full_name: str
    active_count: int


class WorkloadCheckOut(BaseModel):
    threshold: int
    entries: List[WorkloadWarning]


class AssigneesUpdate(BaseModel):
    assignee_ids: List[UUID]
    responsible_assignee_id: Optional[UUID] = None

    @field_validator("assignee_ids")
    @classmethod
    def at_least_one(cls, v):
        if not v:
            raise ValueError("At least one assignee required")
        return v


class SupervisorsUpdate(BaseModel):
    supervisor_ids: List[UUID] = []


class SupervisorOut(BaseModel):
    user_id: UUID
    full_name: str
    job_title: Optional[str] = None
    department_name: Optional[str] = None
    avatar_url: Optional[str] = None

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def _flatten_user(cls, data: Any) -> Any:
        user = getattr(data, "user", None)
        if user is None:
            return data
        return {
            "user_id": data.user_id,
            "full_name": user.full_name,
            "job_title": getattr(user, "job_title", None),
            "department_name": _dept_name(user),
            "avatar_url": f"/api/v1/users/{user.id}/avatar" if getattr(user, "avatar_key", None) else None,
        }


class TaskReviewSubmit(BaseModel):
    """Review-wizard payload — samaradorlik-hpj (EW-2).

    The executor sizes the task, confirms they have seen the priority, and
    either acknowledges the deadline or asks for a new one. Asking for a
    change is mutually exclusive with acknowledging it: `requested_deadline`
    routes to the existing deadline_requests flow and forces deadline_ack
    false, because the executor has explicitly NOT accepted the current date.
    """
    estimate: EffortRange
    priority_ack: bool = False
    deadline_ack: bool = False
    # Optional deadline-change request; when set, a DeadlineChangeRequest row
    # is created and `deadline_reason` is required (the existing flow demands
    # a reason of >= 3 chars).
    requested_deadline: Optional[datetime] = None
    deadline_reason: Optional[str] = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _deadline_branch(self):
        if self.requested_deadline is not None:
            if self.deadline_ack:
                raise ValueError(
                    "Cannot acknowledge the deadline and request a change at once"
                )
            if not self.deadline_reason or len(self.deadline_reason.strip()) < 3:
                raise ValueError(
                    "deadline_reason is required when requesting a deadline change"
                )
            dl = self.requested_deadline
            if dl.tzinfo is None:
                dl = dl.replace(tzinfo=timezone.utc)
            if dl <= datetime.now(timezone.utc):
                raise ValueError("requested_deadline must be in the future")
            object.__setattr__(self, "requested_deadline", dl)
        return self


class TaskReviewOut(BaseModel):
    """Result of the wizard submit — samaradorlik-hpj (EW-2)."""
    task_id: UUID
    user_id: UUID
    effort_estimate: EffortRange
    reviewed_at: datetime
    priority_ack: bool
    deadline_ack: bool
    # Set when the wizard routed a deadline change into deadline_requests.
    deadline_request_id: Optional[UUID] = None
    # True when estimate_upper_bound >= time remaining to the deadline: the
    # plan is impossible as sized and the executor was warned immediately.
    estimate_exceeds_deadline: bool = False

    model_config = {"from_attributes": True}


class PendingApprovalOut(BaseModel):
    """Next pending approver in the active round (TASK_FLOW.md §9)."""
    level: int
    round: int
    approver_id: UUID

    model_config = {"from_attributes": True}


class LastRejectionOut(BaseModel):
    """Latest REJECTED approval surfaced on TaskOut (projects-l350).

    Persists across the in_progress window after a reject so creator + every
    assignee in the delegation chain can see why the task was sent back."""
    approver_id: UUID
    level: int
    round: int
    reason: Optional[str] = None
    decided_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class TaskOut(BaseModel):
    id: UUID
    number: int
    title: str
    description: Optional[str] = None
    type: TaskType
    priority: TaskPriority
    status: TaskStatus
    creator_id: UUID
    # Topshiriqni KIM bergani — har bir ekranda ko'rinishi kerak. Ilgari
    # `creator_id` faqat ruxsat tekshiruvi uchun ishlatilar, ism hech qayerda
    # chizilmasdi, shuning uchun «buni menga kim topshirdi?» degan savolga
    # javob yo'q edi.
    creator_name: Optional[str] = None
    creator_job_title: Optional[str] = None
    creator_department_name: Optional[str] = None
    department_id: Optional[UUID] = None
    # Origin catalogue entry; source_name is resolved from the eager-loaded
    # relationship so ticket views render it without a second round-trip.
    source_id: Optional[UUID] = None
    source_name: Optional[str] = None
    deadline: Optional[datetime] = None
    tags: List[str] = []
    total_paused_minutes: int
    telegram_delivery_count: int = 0
    overdue_reason: Optional[str] = None
    completed_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    cancelled_by: Optional[UUID] = None
    cancellation_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    assignees: List[AssigneeOut] = []
    supervisors: List[SupervisorOut] = []
    active_blocker_count: int = 0
    workload_warnings: Optional[List[WorkloadWarning]] = None
    # TASK_FLOW.md §2.2 sub-state flags surfaced from task_flags (resolved_at IS NULL).
    active_flags: List[TaskFlagType] = []
    # TASK_FLOW.md §11 dependency parents (LOCKED gate).
    depends_on_ids: List[UUID] = []
    # TASK_FLOW.md §9: next pending approver, populated when status=IN_REVIEW.
    pending_approval: Optional[PendingApprovalOut] = None
    # projects-l350: latest REJECTED approval, persists after the task drops
    # back to IN_PROGRESS so the chain can read the rejector's reason without
    # querying /approvals.
    last_rejection: Optional[LastRejectionOut] = None
    # projects-rl1p: hierarchical creator-chain. NULL → root task.
    parent_task_id: Optional[UUID] = None
    # projects-raq5: comment thread counters surfaced on list/detail so clients
    # can render badge + "new comment" dot without an extra round-trip per row.
    # `last_comment_at` is null when the task has no comments. Unread is computed
    # client-side by comparing against a locally-stored last-seen-at per task —
    # the backend has no TaskCommentRead table.
    comment_count: int = 0
    last_comment_at: Optional[datetime] = None
    # task-flow review gate: set when a creation path assigned only the allowed
    # subset and left rejected assignees for a REVIEWER to resolve.
    needs_review: bool = False
    review_reason: Optional[str] = None
    # samaradorlik-3vu: structured form field definitions (may be empty list).
    form_fields: List[TaskFormFieldOut] = []

    model_config = {"from_attributes": True}


class TaskAncestorOut(BaseModel):
    """One ancestor entry in the breadcrumb (root → ... → parent → current)."""
    id: UUID
    title: str
    status: TaskStatus
    creator_id: UUID
    deadline: Optional[datetime] = None

    model_config = {"from_attributes": True}


class TaskChildOut(BaseModel):
    """Direct child of a task — light projection for tree views."""
    id: UUID
    title: str
    status: TaskStatus
    creator_id: UUID
    deadline: Optional[datetime] = None
    assignee_ids: List[UUID] = []

    model_config = {"from_attributes": True}


class TaskDescendantOut(BaseModel):
    """Recursive descendant of a task — flat row carrying parent_task_id so
    callers can rebuild the subtree client-side. Used by the hierarchy
    drill-down view (projects-r4x6)."""
    id: UUID
    title: str
    status: TaskStatus
    creator_id: UUID
    parent_task_id: Optional[UUID] = None
    deadline: Optional[datetime] = None
    assignee_ids: List[UUID] = []

    model_config = {"from_attributes": True}


# projects-xehn: aggregate descendant TaskResponses on root task view.
class SubTaskRef(BaseModel):
    id: UUID
    title: str
    depth: int  # 1 = direct child, 2 = grandchild, ...


class DescendantTaskResponseOut(BaseModel):
    id: UUID
    task_id: UUID
    author_id: UUID
    author: AuthorRef
    comment: Optional[str] = None
    created_at: datetime
    files: List[TaskFileOut] = []
    sub_task: SubTaskRef


class TaskListFilter(BaseModel):
    status: Optional[TaskStatus] = None
    priority: Optional[TaskPriority] = None
    type: Optional[TaskType] = None
    department_id: Optional[UUID] = None
    assignee_id: Optional[UUID] = None
    tag: Optional[str] = None
    deadline_before: Optional[datetime] = None
    deadline_after: Optional[datetime] = None
    search: Optional[str] = None
    page: int = 1
    page_size: int = 20


# ---- task history ----------------------------------------------------------


class TaskHistoryEntryOut(BaseModel):
    id: UUID
    action: str
    old_data: Optional[dict[str, Any]] = None
    new_data: Optional[dict[str, Any]] = None
    user_id: Optional[UUID] = None
    user_email: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TaskHistoryCanViewOut(BaseModel):
    can_view: bool
    is_admin: bool


class TaskHistoryGrantCreate(BaseModel):
    grantee_type: GranteeType
    grantee_id: str = Field(min_length=1, max_length=255)


# ---- executor removal request (TASK_FLOW.md §8) ----------------------------


class ExecutorRemovalRequestCreate(BaseModel):
    reason: str = Field(..., min_length=3, max_length=2000)


class ExecutorRemovalDecision(BaseModel):
    """Body for /removal-requests/{id}/approve|reject — decision_reason optional on approve, required on reject."""
    decision_reason: Optional[str] = Field(None, max_length=2000)


class ExecutorRemovalRequestOut(BaseModel):
    id: UUID
    task_id: UUID
    executor_id: UUID
    reason: str
    status: ExecutorRemovalRequestStatus
    decided_by: Optional[UUID] = None
    decided_at: Optional[datetime] = None
    decision_reason: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TaskHistoryGrantOut(BaseModel):
    id: UUID
    task_id: UUID
    grantee_type: GranteeType
    grantee_id: str
    granted_by: UUID
    granter_email: Optional[str] = None
    granter_name: Optional[str] = None
    granted_at: datetime

    model_config = {"from_attributes": True}


# projects-g8yb: system-wide grant — admin allows a user or role to view
# ANY task's history without per-task bookkeeping.
class TaskHistoryGlobalGrantCreate(BaseModel):
    grantee_type: GranteeType
    grantee_id: str = Field(min_length=1, max_length=255)


class TaskHistoryGlobalGrantOut(BaseModel):
    id: UUID
    grantee_type: GranteeType
    grantee_id: str
    grantee_label: str
    grantee_email: Optional[str] = None
    granted_by: UUID
    granter_email: Optional[str] = None
    granter_name: Optional[str] = None
    granted_at: datetime


class VoiceTaskDraftOut(BaseModel):
    """Ovozdan ajratilgan topshiriq qoralama maydonlari — POST /tasks/voice-draft."""
    transcript: str
    title: str
    description: str
    priority: str
    deadline: Optional[str] = None
