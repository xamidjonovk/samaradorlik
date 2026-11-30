# -*- coding: utf-8 -*-
"""Pydantic contracts for the assistant domain."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SubmissionFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    content_type: str
    size_bytes: int
    created_at: datetime
    # Short-lived presigned link, minted per request for reviewers only.
    url: Optional[str] = None


class SubmissionOut(BaseModel):
    """The original input. Read-only everywhere — no update schema exists."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    creator_id: uuid.UUID
    creator_name: Optional[str] = None
    source_id: Optional[uuid.UUID] = None
    modality: str
    text_input: Optional[str] = None
    transcript: Optional[str] = None
    audio_mime: Optional[str] = None
    audio_bytes: Optional[int] = None
    audio_url: Optional[str] = None
    status: str
    error_message: Optional[str] = None
    created_at: datetime
    files: List[SubmissionFileOut] = []
    draft_id: Optional[uuid.UUID] = None


class DraftAssignee(BaseModel):
    id: uuid.UUID
    full_name: str


class DraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    submission_id: uuid.UUID
    title: Optional[str] = None
    description: Optional[str] = None
    suggested_assignee_ids: List[uuid.UUID] = []
    suggested_assignees: List[DraftAssignee] = []
    deadline: Optional[datetime] = None
    priority: str
    state: str
    error_message: Optional[str] = None
    ai_fields: Optional[dict] = None
    version: int
    reviewed_by: Optional[uuid.UUID] = None
    routed_task_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime
    # The original, inline — the reviewer never has to leave the draft.
    submission: Optional[SubmissionOut] = None

    @field_validator("suggested_assignee_ids", mode="before")
    @classmethod
    def _none_is_empty(cls, v):
        """A draft that never reached the AI has this column NULL.

        `model_validate` used to reject that outright, so every failed
        analysis answered 500 instead of the `Xatolik` draft it had already
        written. An absent list means nobody was suggested — an empty list.
        """
        return v if v is not None else []


class DraftListOut(BaseModel):
    total: int
    items: List[DraftOut]


class SubmissionListOut(BaseModel):
    total: int
    items: List[SubmissionOut]


class DraftUpdate(BaseModel):
    """Every field the reviewer may correct. `version` is mandatory: a stale
    value returns 409 rather than silently overwriting a colleague's edit."""

    version: int
    title: Optional[str] = Field(None, max_length=500)
    description: Optional[str] = None
    suggested_assignee_ids: Optional[List[uuid.UUID]] = None
    deadline: Optional[datetime] = None
    priority: Optional[str] = Field(None, pattern="^(high|medium|low)$")


class DraftRouteIn(BaseModel):
    """Route the draft to executors — mints a real Task through the existing
    task-creation path."""

    version: int
    assignee_ids: List[uuid.UUID] = Field(min_length=1)
    title: Optional[str] = Field(None, max_length=500)
    description: Optional[str] = None
    deadline: Optional[datetime] = None
    priority: Optional[str] = Field(None, pattern="^(high|medium|low)$")
    department_id: Optional[uuid.UUID] = None


class DraftFailIn(BaseModel):
    """Mark a draft as problematic (Xatolikka yuborish)."""

    version: int
    note: str = Field(min_length=3, max_length=2000)


# ---------------------------------------------------------------------------
# One submission → N tasks
# ---------------------------------------------------------------------------
class DraftTaskOut(BaseModel):
    """One extracted task. Editable and routable on its own."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    draft_id: uuid.UUID
    position: int
    title: Optional[str] = None
    description: Optional[str] = None
    assignee_ids: List[uuid.UUID] = []
    assignees: List[DraftAssignee] = []
    deadline: Optional[datetime] = None
    priority: str
    state: str
    ai_fields: Optional[dict] = None
    version: int
    routed_task_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime
    # True when this row was synthesised from the draft's own columns because
    # the group predates the child table. Persisted on first edit.
    synthetic: bool = False

    # ── Ijrochi qayerdan keldi ───────────────────────────────────────────
    # The reviewer has to tell an AI proposal from their own choice at a
    # glance, so all of this travels to the UI.
    suggested_by_ai: bool = False
    ai_mention: Optional[str] = None      # hokim's own wording
    ai_confidence: Optional[str] = None   # high | medium | low
    routed_at: Optional[datetime] = None
    routed_by: Optional[uuid.UUID] = None
    routed_by_name: Optional[str] = None


class DraftTaskUpdate(BaseModel):
    """Reviewer corrections for a single task row."""

    version: int
    title: Optional[str] = Field(None, max_length=500)
    description: Optional[str] = None
    assignee_ids: Optional[List[uuid.UUID]] = None
    deadline: Optional[datetime] = None
    priority: Optional[str] = Field(None, pattern="^(high|medium|low)$")


class DraftTaskCreate(BaseModel):
    """Add a task by hand — used when the analysis extracted none."""

    title: str = Field(min_length=1, max_length=500)
    description: Optional[str] = None
    assignee_ids: List[uuid.UUID] = []
    deadline: Optional[datetime] = None
    priority: str = Field("medium", pattern="^(high|medium|low)$")


class DraftTaskRouteIn(BaseModel):
    """Route ONE task row to its own executors.

    `assignee_ids` deliberately has NO `min_length` here: pydantic would reject
    an empty list with its own English message ("List should have at least 1
    item…"), and no English may reach this UI. The handler enforces the rule
    and answers 422 in Uzbek instead.
    """

    version: int
    assignee_ids: List[uuid.UUID] = []
    title: Optional[str] = Field(None, max_length=500)
    description: Optional[str] = None
    deadline: Optional[datetime] = None
    priority: Optional[str] = Field(None, pattern="^(high|medium|low)$")
    department_id: Optional[uuid.UUID] = None


class DraftRouteAllItem(BaseModel):
    task_id: uuid.UUID
    version: int
    # Bo'sh ro'yxat bu yerda ham qabul qilinadi va handlerda o'zbekcha xato
    # bilan rad etiladi — pydantic ning inglizcha matni chiqmasligi uchun.
    assignee_ids: List[uuid.UUID] = []
    # Ko'rib chiquvchining saqlanmagan tahrirlari. Ilgari bu maydonlar yo'q
    # edi va "Hammasini yo'naltirish" faqat ijrochini yuborardi — natijada
    # xodim matnni tuzatib, saqlamasdan yuborsa, ijrochiga AI ning tuzatilmagan
    # matni ketardi va tuzatish jimgina yo'qolardi. Hammasi IXTIYORIY, shuning
    # uchun eski chaqiruvchi buzilmaydi.
    title: Optional[str] = Field(None, max_length=500)
    description: Optional[str] = None
    deadline: Optional[datetime] = None
    priority: Optional[str] = Field(None, pattern="^(high|medium|low)$")


class DraftRouteAllIn(BaseModel):
    """Route every pending row of a group in one call."""

    items: List[DraftRouteAllItem] = Field(min_length=1)
    department_id: Optional[uuid.UUID] = None


class DraftRouteAllResult(BaseModel):
    task_id: uuid.UUID
    ok: bool
    error: Optional[str] = None


class DraftGroupOut(BaseModel):
    """A submission plus every task extracted from it.

    The original appears ONCE, at the top of the group — it belongs to the
    submission, not to each task.
    """

    draft_id: uuid.UUID
    submission_id: uuid.UUID
    state: str
    error_message: Optional[str] = None
    version: int
    created_at: datetime
    updated_at: datetime
    submission: Optional[SubmissionOut] = None
    tasks: List[DraftTaskOut] = []
    # True when the analysis finished but found no task at all (§10). The card
    # shows a calm empty state instead of inventing a task.
    no_tasks: bool = False
    # The analysis DID extract tasks, but the reviewer deleted every one of
    # them. Distinct from `no_tasks`: the card must not claim nothing was
    # identified when the reviewer is the one who removed the rows.
    all_deleted: bool = False
    # How many rows of this group are still unrouted, regardless of which
    # bucket the caller asked for — lets the routed tab say "2 ta hali navbatda"
    # without a second request.
    pending_count: int = 0
    routed_count: int = 0


class DraftGroupListOut(BaseModel):
    total: int
    items: List[DraftGroupOut]
    # Set when the day held more rows than the page limit, so the UI can say so
    # rather than silently truncating.
    truncated: bool = False


class DayCountOut(BaseModel):
    """One calendar day and how many groups landed on it."""

    day: str  # YYYY-MM-DD in the caller's own offset
    total: int
    pending: int


class PendingCountOut(BaseModel):
    count: int


class DraftEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: Optional[uuid.UUID] = None
    actor_name: Optional[str] = None
    from_state: Optional[str] = None
    to_state: str
    note: Optional[str] = None
    created_at: datetime
