import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.session import Base


class ActivityWeight(Base):
    """Per-audit-action contribution to a user's daily activity score.

    An action ABSENT from this table scores nothing, because the aggregation
    query inner-joins against it. That is how system-generated noise
    (`*_auto`, `ai_created`, `auto_created`) is excluded without a blocklist.
    """

    __tablename__ = "activity_weights"

    action: Mapped[str] = mapped_column(String(50), primary_key=True)
    category: Mapped[str] = mapped_column(String(20), nullable=False)  # task | auth | other
    weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    label_uz: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
