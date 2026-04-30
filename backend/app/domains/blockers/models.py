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
    # TASK_FLOW.md §6: automatic blocker raised by the deadline scanner when
    # a parent (depends_on) task passes its deadline before completing.
    DEPENDENCY_OVERDUE = "dependency_overdue"


class BlockerStatus(str, enum.Enum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"       # Rahbar ko'rdi
    RESOLVED = "resolved"


class Blocker(Base):
    __tablename__ = "blockers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    # Nullable: system-raised auto blockers (DEPENDENCY_OVERDUE) have no human reporter.
    reporter_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    resolver_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    # For DEPENDENCY_OVERDUE: the parent (depends_on) task whose overdue
    # deadline triggered this auto-blocker. Used to find + auto-resolve when
    # the parent completes or its deadline is extended.
    source_task_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), index=True
    )

    type: Mapped[BlockerType] = mapped_column(SAEnum(BlockerType), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[BlockerStatus] = mapped_column(SAEnum(BlockerStatus), default=BlockerStatus.OPEN, nullable=False)

    # Track how long deadline was paused due to this blocker
    paused_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_minutes: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    task: Mapped["Task"] = relationship(
        "Task", back_populates="blockers", foreign_keys=[task_id]
    )
    source_task: Mapped["Task | None"] = relationship(
        "Task", foreign_keys=[source_task_id]
    )
    reporter: Mapped["User | None"] = relationship("User", foreign_keys=[reporter_id])
    resolver: Mapped["User | None"] = relationship("User", foreign_keys=[resolver_id])
