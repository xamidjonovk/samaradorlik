# -*- coding: utf-8 -*-
"""Virtual office ORM models.

`VoSession` — bitta ovoz/chat/hujjat seansini saqlaydi: manba audio (MinIO
kaliti), transkripsiya, xulosa, agentogram xabarlari (JSON) va shu seansdan
yaratilgan real core Task id'lari. Topshiriqlarning o'zi `tasks` jadvalida
(VoSession ularni faqat kuzatadi — provenance uchun).
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.session import Base


class VoSession(Base):
    __tablename__ = "vo_sessions"
    __table_args__ = (
        # Composite index backing "sessions I created, newest first" queries.
        # Supersedes a plain created_at index that was declared here but never
        # actually existed in the DB (samaradorlik-dx7).
        Index("ix_vo_sessions_creator_created", "creator_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Ofis egasi / topshiriqni bergan (hokim yoki bo'lim boshlig'i)
    creator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # audio | chat | document
    source_type: Mapped[str] = mapped_column(String(16), nullable=False, default="chat")
    # MinIO obyekt kaliti (audio yoki hujjat fayli uchun) — chat uchun None
    source_key: Mapped[str | None] = mapped_column(String(512))
    source_filename: Mapped[str | None] = mapped_column(String(512))

    transcript: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)

    # uploaded | processing | done | failed
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="uploaded", index=True)
    error_message: Mapped[str | None] = mapped_column(Text)

    # Agentogram suhbati: [{role, name, text, ts}] — frontend animatsiya uchun
    messages: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    # Shu seansdan yaratilgan core Task id'lari (str UUID ro'yxati)
    created_task_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<VoSession {self.id} {self.source_type}/{self.status}>"
