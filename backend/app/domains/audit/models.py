import uuid
from datetime import datetime
from sqlalchemy import String, ForeignKey, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB

from app.shared.db.session import Base


class AuditLog(Base):
    """
    Append-only audit log. No UPDATE or DELETE allowed on this table.
    Enforced via DB trigger + service layer.
    """
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    entity_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # e.g. "task", "blocker", "user", "department"
    entity_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)

    action: Mapped[str] = mapped_column(String(50), nullable=False)
    # e.g. "created", "status_changed", "assigned", "deadline_updated", "deleted"

    old_data: Mapped[dict | None] = mapped_column(JSONB)
    new_data: Mapped[dict | None] = mapped_column(JSONB)

    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    user_email: Mapped[str | None] = mapped_column(String(255))  # denormalized, in case user deleted

    ip_address: Mapped[str | None] = mapped_column(String(45))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, index=True)

    user: Mapped["User | None"] = relationship("User")
