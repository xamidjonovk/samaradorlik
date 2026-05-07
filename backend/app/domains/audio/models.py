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
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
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
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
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

    chunks: Mapped[list[AudioChunk]] = relationship(
        "AudioChunk", back_populates="session", cascade="all, delete-orphan"
    )
    transcripts: Mapped[list[AudioTranscript]] = relationship(
        "AudioTranscript", back_populates="session", cascade="all, delete-orphan"
    )


class AudioChunk(Base):
    __tablename__ = "audio_chunks"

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
    is_final: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    # Optional speaker label (set after diarization in Phase 3)
    speaker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    session: Mapped[AudioSession] = relationship(
        "AudioSession", back_populates="transcripts"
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
