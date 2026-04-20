import enum
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class PushPriority(str, enum.Enum):
    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"


class IOSInterruptionLevel(str, enum.Enum):
    ACTIVE = "active"
    PASSIVE = "passive"
    TIME_SENSITIVE = "time_sensitive"
    CRITICAL = "critical"


class NotificationPolicy(Base):
    """Admin-tunable push delivery policy per event_type.

    event_type is a free-form dotted string (task.assigned, blocker.created,
    deadline_request.submitted, kpi.weekly, etc) to allow new events without
    schema migrations.
    """
    __tablename__ = "notification_policy"

    event_type: Mapped[str] = mapped_column(String(64), primary_key=True)

    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    priority: Mapped[PushPriority] = mapped_column(
        SAEnum(PushPriority, name="pushpriority", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=PushPriority.NORMAL,
    )
    ttl_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=86400)
    android_channel_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ios_interruption_level: Mapped[IOSInterruptionLevel] = mapped_column(
        SAEnum(
            IOSInterruptionLevel,
            name="iosinterruptionlevel",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=IOSInterruptionLevel.ACTIVE,
    )
    require_biometric_unlock: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    quiet_hours_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quiet_hours_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quiet_hours_respect: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
