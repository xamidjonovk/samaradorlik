"""Task sources bounded context — ORM models.

Owns the `task_sources` lookup table: a flat, admin-maintained catalogue of
where a task originated (e.g. "Vazirlar Mahkamasi qarori", "Fuqaro murojaati").
Tasks reference it via the nullable `tasks.source_id` FK — a task without a
source is perfectly valid, so the FK is never required.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.session import Base


class TaskSource(Base):
    __tablename__ = "task_sources"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    # Admin-controlled display order (drag-and-drop on the admin page). Ties
    # fall back to name so the list is deterministic even before a first drag.
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<TaskSource {self.name}>"
