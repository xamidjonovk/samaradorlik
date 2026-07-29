"""Audio pipeline bounded context — ORM models.

AudioSession   — one meeting recording session per user.
AudioChunk     — raw audio chunk uploaded from browser; carries minio_key.
AudioTranscript — STT output per session (partial or final).
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    Float,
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


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class AudioSessionStatus(str, enum.Enum):
    RECORDING = "recording"
    ENDED = "ended"
    PROCESSING = "processing"
    DONE = "done"
    ERROR = "error"


class AudioChunkStatus(str, enum.Enum):
    PENDING = "pending"      # received, not yet in MinIO
    STORED = "stored"        # persisted to MinIO audio-chunks bucket
    QUEUED = "queued"        # Kafka message produced for STT worker
    ERROR = "error"          # storage / produce failed


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------

class AudioSession(Base):
    __tablename__ = "audio_sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        index=True,
    )
    status: Mapped[AudioSessionStatus] = mapped_column(
        SAEnum(
            AudioSessionStatus,
            name="audiosessionstatus",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=AudioSessionStatus.RECORDING,
        server_default=AudioSessionStatus.RECORDING.value,
    )
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # WS heartbeat state (projects-xqyx)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    heartbeat_grace_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, default=120, server_default="120"
    )
    # Populated when status=ERROR — human-readable reason code
    # (e.g. 'audio_too_short', 'gemini_empty_response')
    error_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Recurring meeting template (projects-asi3) — optional
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("meeting_templates.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    chunks: Mapped[list[AudioChunk]] = relationship(
        "AudioChunk", back_populates="session", cascade="all, delete-orphan"
    )
    transcripts: Mapped[list[AudioTranscript]] = relationship(
        "AudioTranscript", back_populates="session", cascade="all, delete-orphan"
    )
    template: Mapped[MeetingTemplate | None] = relationship(
        "MeetingTemplate", foreign_keys=[template_id], lazy="select"
    )


class AudioChunk(Base):
    __tablename__ = "audio_chunks"
    # Idempotent retry guarantee — a single (session, sequence) pair can only
    # exist once. The API pre-checks this pair for fast happy-path reuse;
    # the DB constraint is defense in depth against concurrent retries.
    __table_args__ = (
        UniqueConstraint(
            "session_id", "sequence", name="uq_audio_chunks_session_sequence"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    checksum: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # MinIO object key — populated after successful put_object
    minio_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[AudioChunkStatus] = mapped_column(
        SAEnum(
            AudioChunkStatus,
            name="audiochunkstatus",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=AudioChunkStatus.PENDING,
        server_default=AudioChunkStatus.PENDING.value,
    )
    retry_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    session: Mapped[AudioSession] = relationship("AudioSession", back_populates="chunks")


class AudioTranscript(Base):
    __tablename__ = "audio_transcripts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # is_final: always True under the Gemini batch model (one row per session).
    # Kept for query compatibility; dropped from app logic — see projects-ma43.
    is_final: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    # Optional speaker label (set after diarization in Phase 3)
    speaker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Gemini batch STT fields (projects-7zhw / projects-2per)
    utterances: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    gemini_file_uri: Mapped[str | None] = mapped_column(String(512), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Sentiment / urgency analysis flags (projects-q8ro).
    # List of {type, summary, segment_start_ms, segment_end_ms} dicts.
    # Types: "urgent", "blocked", "conflict"
    flags: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    # Fraction 0.0–1.0: ratio of task-dense utterances to total (projects-q8ro)
    action_density: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    session: Mapped[AudioSession] = relationship(
        "AudioSession", back_populates="transcripts"
    )


class MeetingTemplate(Base):
    """Recurring meeting type template for context-aware AI extraction.

    Users tag a session with a template to give the AI prior knowledge about
    expected participants, agenda structure, and typical task types.

    Projects: projects-asi3
    """
    __tablename__ = "meeting_templates"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # E.g. "weekly_planning", "monthly_review", "daily_standup", "custom"
    meeting_type: Mapped[str] = mapped_column(String(100), nullable=False, default="custom")
    # JSON list of {name: str, role: str} dicts — expected attendees
    expected_participants: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    # Free-text agenda structure description — fed into Gemini prompt
    agenda_structure: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON list of strings — typical task types extracted from this meeting kind
    typical_task_types: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AiTaskCandidateStatus(str, enum.Enum):
    """Review lifecycle for AI-extracted task candidates.

    PENDING_REVIEW → user has not yet acted on this candidate.
    APPROVED        → user confirmed; real Task row created (task_id populated).
    REJECTED        → user discarded the candidate.
    """
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"


class AiTaskCandidate(Base):
    """Staging row for an AI-extracted task suggestion.

    Written by ai_task_agent_worker when AI_TASK_REVIEW_MODE=true.
    The reviewer approves → a real Task is created and task_id is set.
    The reviewer rejects → rejection_reason is recorded and status flips.

    Fields mirror the ai.task.commands payload plus review metadata.
    """
    __tablename__ = "ai_task_candidates"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # Source provenance
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    transcript_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_transcripts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )

    # AI-extracted task fields (editable before approval)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    assignee_role: Mapped[str | None] = mapped_column(String(255), nullable=True)
    deadline_raw: Mapped[str | None] = mapped_column(String(100), nullable=True)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    # Audio-anchored segment timestamps (projects-7zhw / projects-f21u)
    segment_start_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    segment_end_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Assignee hint from transcript (projects-7zhw / projects-f21u)
    assignee_name_hint: Mapped[str | None] = mapped_column(String(255), nullable=True)
    suggested_assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Review state
    status: Mapped[AiTaskCandidateStatus] = mapped_column(
        SAEnum(
            AiTaskCandidateStatus,
            name="aitaskcandidatestatus",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=AiTaskCandidateStatus.PENDING_REVIEW,
        index=True,
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # After approval: points to the real Task row created
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tasks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class PipelineRunStatus(str, enum.Enum):
    """Lifecycle of one session's AI processing pipeline run.

    Mirrors Temporal.io workflow states without requiring the server:
      PENDING      — created but not yet started
      RUNNING      — actively executing a step
      COMPLETED    — all steps finished successfully
      FAILED       — permanent failure; error_reason recorded
      RETRYING     — transient failure; will be retried by Kafka redeliver
    """
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    RETRYING = "retrying"


class PipelineStep(str, enum.Enum):
    """Ordered steps in the audio AI pipeline.

    Each step is a checkpoint — if the worker crashes, it resumes from
    the last completed step on the next Kafka redeliver.

    Step order:
      DOWNLOAD_CHUNKS  → MinIO fetch + ffmpeg concat + re-encode
      TRANSCRIBE       → Gemini batch STT → utterances JSONB
      ANALYZE          → LLM task/report/flag extraction
      CREATE_TASKS     → write ai_task_candidates or live tasks
    """
    DOWNLOAD_CHUNKS = "download_chunks"
    TRANSCRIBE = "transcribe"
    ANALYZE = "analyze"
    CREATE_TASKS = "create_tasks"


class PipelineRun(Base):
    """Durable workflow state for one session's AI processing pipeline.

    Provides the key benefit of Temporal.io workflows (crash-safe resume
    from last checkpoint) without deploying a Temporal server.

    One row is created when audio.session.finalize is consumed.  The worker
    updates current_step and step_completions as each step finishes.  If the
    worker crashes mid-step, Kafka redelivers the message and the consumer
    calls resume_pipeline_run() which skips already-completed steps.

    Projects: projects-n01j
    """
    __tablename__ = "pipeline_runs"
    __table_args__ = (
        # DB has this as a separate UNIQUE CONSTRAINT (pipeline_runs_session_id_key)
        # distinct from the plain btree index below (ix_pipeline_runs_session_id) —
        # two objects, not one combined unique index. Reproduce both faithfully.
        UniqueConstraint("session_id", name="pipeline_runs_session_id_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,   # one run per session at a time (uniqueness via __table_args__)
    )
    status: Mapped[PipelineRunStatus] = mapped_column(
        SAEnum(
            PipelineRunStatus,
            name="pipelinerunstatus",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=PipelineRunStatus.PENDING,
        server_default=PipelineRunStatus.PENDING.value,
        index=True,
    )
    # The step currently executing (or last attempted).
    current_step: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # JSONB map of step_name → {"completed_at": ISO str, "result": partial dict}
    # Written atomically after each step succeeds. On resume, steps present
    # here are skipped. This is the "workflow history" Temporal maintains.
    step_completions: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Human-readable error from the failing step
    error_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # Retry counter — incremented each time Kafka redelivers this session
    retry_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class AiMeetingReport(Base):
    """AI-extracted report request from a meeting transcript.

    Stored by ai_task_agent_worker when processing ai.task.commands.
    One row per report item extracted from the meeting. Not the same as
    the KPI reports domain — these are unstructured summaries captured
    verbatim from the meeting for audit and follow-up.
    """
    __tablename__ = "ai_meeting_reports"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # FK to the audio session that produced this report (nullable: session may
    # have been purged or the UUID may be invalid in edge-cases).
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # FK to the transcript row (nullable for same reason as session_id).
    transcript_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("audio_transcripts.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    report_type: Mapped[str] = mapped_column(String(100), nullable=False)
    department_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
