"""Majlis (scheduled meeting) bounded context — ORM models.

Majlis            — one scheduled meeting: name, description, when, who created it.
MajlisParticipant — one invited person, plus that person's delivery state.
MajlisFile        — one attachment, stored in MinIO exactly like assistant uploads.

NOT the same thing as `audio.AudioSession` / `audio.MeetingTemplate`. Those
record a meeting that is *happening now* (microphone → transcript → AI task
extraction). This context schedules a meeting that will happen *later* and
tells the invited people about it. The two never share a row.

Timezone contract (see service.py): every timestamp here is UTC. Asia/Tashkent
exists only at the edges — the form the user types into, and the day boundary
used by the calendar and the sidebar badge.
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
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.session import Base


#: Attachment limits — deliberately the same numbers the Topshiriq assistenti
#: enforces (assistant/api.py). A second, different limit would be a trap.
MAX_FILES_PER_MAJLIS = 10

#: How long before the meeting the reminder goes out.
REMINDER_LEAD_HOURS = 2


class MajlisStatus(str, enum.Enum):
    SCHEDULED = "scheduled"
    CANCELLED = "cancelled"


class NoticeStatus(str, enum.Enum):
    """Per-participant delivery outcome for the creation notice.

    Mirrors the shape `telegram.sender.send_to_user` returns so the UI can say
    *why* someone was not reached instead of silently dropping them.
    """
    SENT = "sent"
    NOT_LINKED = "not_linked"          # user has no telegram_user_id
    QUIET_HOURS = "quiet_hours"
    USER_MUTED = "user_muted"
    POLICY_DISABLED = "policy_disabled"
    NOT_CONFIGURED = "not_configured"  # no bot token on this deployment
    FAILED = "failed"                  # Telegram returned an error


class Majlis(Base):
    __tablename__ = "majlis"
    __table_args__ = (
        # The beat sweep and the month query both filter on (starts_at, status).
        Index("ix_majlis_starts_at_status", "starts_at", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    #: Majlis joyi — xona nomi, manzil YOKI onlayn havola (Zoom/Telemost va h.k.).
    #: Ataylab bitta erkin matn maydoni: hokimlikda majlis goh zalda, goh
    #: onlayn bo'ladi, ba'zan ikkalasi ham ("Katta zal + Zoom"). Ikkita alohida
    #: maydon (xona / havola) bu holatni ifodalay olmasdi.
    location: Mapped[str | None] = mapped_column(String(500), nullable=True)

    #: UTC. The form sends Asia/Tashkent wall time; the schema converts.
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    #: Only consumer today is the sidebar badge ("not yet finished"). Not on
    #: the create form — the spec listed five fields and this is not one.
    duration_minutes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=60, server_default="60"
    )

    creator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )

    status: Mapped[MajlisStatus] = mapped_column(
        SAEnum(
            MajlisStatus,
            name="majlisstatus",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=MajlisStatus.SCHEDULED,
        server_default=MajlisStatus.SCHEDULED.value,
    )

    #: True when the meeting was created less than REMINDER_LEAD_HOURS before
    #: it starts. The creation notice already reached everyone minutes ago; a
    #: near-identical reminder would be noise, so the sweep skips this row.
    skip_reminder: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    #: Which `starts_at` value the current reminder arming refers to. When the
    #: time moves, service.py compares against this to decide whether to re-arm.
    reminder_armed_for: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
        nullable=False,
    )

    participants: Mapped[list["MajlisParticipant"]] = relationship(
        "MajlisParticipant",
        back_populates="majlis",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    files: Mapped[list["MajlisFile"]] = relationship(
        "MajlisFile",
        back_populates="majlis",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    creator = relationship("User", foreign_keys=[creator_id], lazy="selectin")


class MajlisParticipant(Base):
    """One invited person.

    Idempotency lives HERE, not on `majlis`, because sending happens per
    person. A single meeting-level flag could not express "reached 7 of 10",
    and it would leave a late-added participant permanently un-notified.
    """
    __tablename__ = "majlis_participant"

    majlis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("majlis.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True, index=True,
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    #: Creation notice — set once, never re-sent.
    notice_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notice_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notice_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    #: 2-hour reminder — set once per arming. Cleared when the meeting moves
    #: far enough into the future to deserve a fresh reminder.
    reminder_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reminder_status: Mapped[str | None] = mapped_column(String(32), nullable=True)

    majlis: Mapped[Majlis] = relationship("Majlis", back_populates="participants")
    user = relationship("User", foreign_keys=[user_id], lazy="selectin")


class MajlisFile(Base):
    """One attachment.

    Served by a permission-checked stream endpoint, never a presigned or raw
    bucket URL — same rule the Topshiriq attachments follow.
    """
    __tablename__ = "majlis_file"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    majlis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("majlis.id", ondelete="CASCADE"),
        nullable=False, index=True,
    )
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    majlis: Mapped[Majlis] = relationship("Majlis", back_populates="files")
