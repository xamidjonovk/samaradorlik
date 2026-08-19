# -*- coding: utf-8 -*-
"""Assistant domain tables — submissions (immutable), drafts, draft events.

Three new tables. Nothing existing is touched: `ai_task_candidates` keeps
serving the meetings queue, `vo_sessions` keeps serving the virtual office.

Retention: audio and attachments live in MinIO under `assistant/<submission>/…`
and are readable only through a presigned URL minted for a reviewer.
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.session import Base


class SubmissionModality(str, enum.Enum):
    """How the hokim captured the request. `MIXED` = more than one at once."""

    VOICE = "voice"
    TEXT = "text"
    FILE = "file"
    MIXED = "mixed"


class SubmissionStatus(str, enum.Enum):
    """Analysis status of the raw submission.

    The row is written BEFORE analysis runs, so a failed or crashed analysis
    can never lose what the hokim said.
    """

    NEW = "new"
    ANALYZING = "analyzing"
    ANALYZED = "analyzed"
    FAILED = "failed"


class DraftState(str, enum.Enum):
    """Exactly the lifecycle in the spec — no extra states.

    Yangi → Tahlil qilinmoqda → Tahrirda → Yo'naltirildi
                        ↓
                     Xatolik
    """

    NEW = "new"
    ANALYZING = "analyzing"
    EDITING = "editing"
    ROUTED = "routed"
    FAILED = "failed"


class AssistantSubmission(Base):
    """The original, exactly as the hokim sent it. Append-only.

    No update or delete path exists in the API by design — this is the audit
    trail behind every draft.
    """

    __tablename__ = "assistant_submissions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    creator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    # Kept on the immutable submission so every routed draft task inherits the
    # origin selected by the sender.
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("task_sources.id", ondelete="SET NULL"), index=True
    )

    modality: Mapped[str] = mapped_column(String(16), nullable=False)

    # Raw inputs — any combination may be present in one submission.
    text_input: Mapped[str | None] = mapped_column(Text)
    transcript: Mapped[str | None] = mapped_column(Text)
    audio_key: Mapped[str | None] = mapped_column(String(512))
    audio_mime: Mapped[str | None] = mapped_column(String(128))
    audio_bytes: Mapped[int | None] = mapped_column(Integer)

    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=SubmissionStatus.NEW.value, index=True
    )
    error_message: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_assistant_submissions_created_at", "created_at"),
    )


class AssistantSubmissionFile(Base):
    """One attachment. Stored in MinIO, never in the database."""

    __tablename__ = "assistant_submission_files"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    submission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("assistant_submissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    filename: Mapped[str] = mapped_column(String(512), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AssistantDraft(Base):
    """What the AI extracted — editable by the reviewing staff member.

    `ai_fields` keeps the AI's own values untouched even after the reviewer
    edits the row, so the UI can mark what was inferred versus what the hokim
    stated. `version` guards concurrent edits (409 instead of silent
    overwrite).
    """

    __tablename__ = "assistant_drafts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    submission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("assistant_submissions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    title: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    suggested_assignee_ids: Mapped[list | None] = mapped_column(JSONB)
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")

    state: Mapped[str] = mapped_column(
        String(16), nullable=False, default=DraftState.NEW.value, index=True
    )
    error_message: Mapped[str | None] = mapped_column(Text)

    # AI's original extraction, kept for the "AI aniqladi" markers.
    ai_fields: Mapped[dict | None] = mapped_column(JSONB)

    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    routed_task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL")
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class DraftTaskState(str, enum.Enum):
    """Lifecycle of ONE extracted task inside a draft group.

    `DELETED` is soft — the row stays for the audit trail, it simply leaves
    the reviewer's screen and stops counting towards the sidebar badge.
    """

    EDITING = "editing"
    ROUTED = "routed"
    DELETED = "deleted"


class AssistantDraftTask(Base):
    """One task extracted from a submission. A submission may produce several.

    Why a child table rather than more columns on `assistant_drafts`: a single
    recording can carry instructions for three different executors, each with
    its own deadline, priority and assignee. `assistant_drafts` keeps its
    single-task columns filled with the first row so every existing consumer
    goes on working unchanged.
    """

    __tablename__ = "assistant_draft_tasks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    draft_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("assistant_drafts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # The order the AI listed them in — stable across edits.
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    title: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    assignee_ids: Mapped[list | None] = mapped_column(JSONB)
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")

    state: Mapped[str] = mapped_column(
        String(16), nullable=False, default=DraftTaskState.EDITING.value, index=True
    )

    # This row's own AI extraction, untouched by reviewer edits.
    ai_fields: Mapped[dict | None] = mapped_column(JSONB)

    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    routed_task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL")
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Who sent this task out, and when. `reviewed_by` cannot answer that — it
    # is overwritten by every edit.
    routed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    routed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    # Executor provenance. A reviewer must be able to tell an AI proposal from
    # their own choice at a glance — a confidently wrong executor is worse than
    # an empty field, because it gets skimmed past.
    suggested_by_ai: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # The hokim's own wording ("moliya bo'limi tayyorlasin"), kept so the
    # reviewer can see what was actually said when nothing could be resolved.
    ai_mention: Mapped[str | None] = mapped_column(String(300))
    ai_confidence: Mapped[str | None] = mapped_column(String(10))  # high|medium|low

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class AssistantDraftEvent(Base):
    """Append-only transition log: who moved the draft, when, and why."""

    __tablename__ = "assistant_draft_events"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    draft_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("assistant_drafts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    from_state: Mapped[str | None] = mapped_column(String(16))
    to_state: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
