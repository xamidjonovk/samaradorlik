import enum
import uuid
from datetime import datetime, date

from sqlalchemy import (
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class DeptHolidayOverrideKind(str, enum.Enum):
    ADD = "add"
    SKIP = "skip"


class DepartmentWorkConfig(Base):
    __tablename__ = "department_work_config"

    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="CASCADE"),
        primary_key=True,
    )
    work_start_hour: Mapped[int | None] = mapped_column(Integer, nullable=True)
    work_end_hour: Mapped[int | None] = mapped_column(Integer, nullable=True)
    work_days: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    timezone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class DepartmentHolidayOverride(Base):
    __tablename__ = "department_holiday_override"
    __table_args__ = (
        UniqueConstraint(
            "department_id",
            "holiday_date",
            "kind",
            name="uq_dept_holiday_override_dept_date_kind",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False)
    kind: Mapped[DeptHolidayOverrideKind] = mapped_column(
        SAEnum(
            DeptHolidayOverrideKind,
            name="deptholidayoverridekind",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
    )
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
