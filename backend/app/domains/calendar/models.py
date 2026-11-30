import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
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
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.session import Base


SYSTEM_CONFIG_SINGLETON_ID = 1


class SystemConfig(Base):
    __tablename__ = "system_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=SYSTEM_CONFIG_SINGLETON_ID)
    work_start_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=9)
    work_end_hour: Mapped[int] = mapped_column(Integer, nullable=False, default=18)
    # 0=Mon ... 6=Sun
    work_days: Mapped[list] = mapped_column(JSONB, nullable=False, default=lambda: [0, 1, 2, 3, 4])
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Tashkent")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)


class Holiday(Base):
    __tablename__ = "holidays"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # If true, repeats annually (matched by month-day)
    is_recurring: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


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

    # One-way ref so UoW knows insert order (no back_populates — calendar
    # domain depends on departments, not vice versa).
    department = relationship("Department", foreign_keys=[department_id])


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

    department = relationship("Department", foreign_keys=[department_id])
