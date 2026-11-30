import enum
import uuid
from datetime import datetime, time

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, ForeignKey, Integer, String, Text, Time
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.session import Base


class RecurrenceType(str, enum.Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"


class TaskRecurrence(Base):
    """TZ §4: recurring task generator. Hourly Celery job materializes a Task
    when next_run_at <= now, then advances next_run_at via cron_expr.

    Two modes:
    - Legacy (recurrence_type IS NULL): caller supplies cron_expr and
      deadline_offset_hours. Unchanged behaviour.
    - Structured (recurrence_type IS NOT NULL): backend derives cron_expr from
      the structured fields; deadline = same day at time_of_day (local).
    """

    __tablename__ = "task_recurrences"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    cron_expr: Mapped[str] = mapped_column(String(120), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Tashkent")

    template_task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )

    deadline_offset_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)

    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # --- Structured recurrence fields (samaradorlik-5ti.1) ---
    # All nullable so legacy raw-cron rows are unaffected.
    recurrence_type: Mapped[RecurrenceType | None] = mapped_column(
        SAEnum(
            RecurrenceType,
            name="recurrencetype",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=True,
    )
    time_of_day: Mapped[time | None] = mapped_column(Time, nullable=True)
    # 0=Monday..6=Sunday (spec convention; same as Python weekday())
    day_of_week: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 1-31
    day_of_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # JSONB list of months, e.g. [1, 4, 7, 10] for quarterly
    quarter_start_month: Mapped[list | None] = mapped_column(JSONB, nullable=True)

    template_task = relationship("Task", foreign_keys=[template_task_id])
    creator = relationship("User", foreign_keys=[created_by])
