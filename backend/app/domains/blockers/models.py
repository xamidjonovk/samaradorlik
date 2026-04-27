import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.session import Base


class BlockerType(str, enum.Enum):
    TECHNICAL = "technical"             # Texnik muammo
    MISSING_INFO = "missing_info"       # Axborot yetishmasligi
    WAITING_DEPT = "waiting_dept"       # Boshqa bo'lim kutish
    RESOURCE = "resource"               # Resurs yetishmasligi
    OTHER = "other"


class BlockerStatus(str, enum.Enum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"       # Rahbar ko'rdi
    RESOLVED = "resolved"


class Blocker(Base):
    __tablename__ = "blockers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    reporter_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    resolver_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))

    type: Mapped[BlockerType] = mapped_column(SAEnum(BlockerType), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[BlockerStatus] = mapped_column(SAEnum(BlockerStatus), default=BlockerStatus.OPEN, nullable=False)

    # Track how long deadline was paused due to this blocker
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_minutes: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    task: Mapped["Task"] = relationship("Task", back_populates="blockers")
    reporter: Mapped["User"] = relationship("User", foreign_keys=[reporter_id])
    resolver: Mapped["User | None"] = relationship("User", foreign_keys=[resolver_id])
