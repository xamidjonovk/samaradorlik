import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum as SAEnum, ForeignKey, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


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
