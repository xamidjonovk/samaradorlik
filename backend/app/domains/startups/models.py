"""Startups bounded context — ORM models.

Owns the Startup aggregate: Startup + links, files, members, status_changes.
STATUS_TRANSITIONS guards every status mutation (forward-only by default;
super_admin bypass handled in service layer).
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.session import Base


class StartupStatus(str, enum.Enum):
    IDEA = "idea"
    MVP = "mvp"
    DEV = "dev"
    PROD = "prod"


# Forward-only state machine. super_admin bypass is enforced in the service layer.
STATUS_TRANSITIONS: dict[StartupStatus, list[StartupStatus]] = {
    StartupStatus.IDEA: [StartupStatus.MVP],
    StartupStatus.MVP: [StartupStatus.DEV],
    StartupStatus.DEV: [StartupStatus.PROD],
    StartupStatus.PROD: [],
}


class Startup(Base):
    __tablename__ = "startups"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    idea: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[StartupStatus] = mapped_column(
        SAEnum(StartupStatus, name="startupstatus", create_type=False, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=StartupStatus.IDEA,
        server_default="idea",
        index=True,
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    links: Mapped[list["StartupLink"]] = relationship(
        "StartupLink", back_populates="startup", cascade="all, delete-orphan"
    )
    files: Mapped[list["StartupFile"]] = relationship(
        "StartupFile", back_populates="startup", cascade="all, delete-orphan"
    )
    members: Mapped[list["StartupMember"]] = relationship(
        "StartupMember", back_populates="startup", cascade="all, delete-orphan"
    )
    status_changes: Mapped[list["StartupStatusChange"]] = relationship(
        "StartupStatusChange",
        back_populates="startup",
        cascade="all, delete-orphan",
        order_by="StartupStatusChange.created_at",
    )


class StartupLink(Base):
    __tablename__ = "startup_links"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("startups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    startup: Mapped["Startup"] = relationship("Startup", back_populates="links")


class StartupFile(Base):
    __tablename__ = "startup_files"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("startups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    minio_key: Mapped[str] = mapped_column(Text, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    startup: Mapped["Startup"] = relationship("Startup", back_populates="files")


class StartupMember(Base):
    __tablename__ = "startup_members"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("startups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    role_label: Mapped[str] = mapped_column(String(100), nullable=False)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    startup: Mapped["Startup"] = relationship("Startup", back_populates="members")

    __table_args__ = (
        UniqueConstraint("startup_id", "user_id", name="uq_startup_members_startup_user"),
    )


class StartupStatusChange(Base):
    __tablename__ = "startup_status_changes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    startup_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("startups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_status: Mapped[StartupStatus | None] = mapped_column(
        SAEnum(StartupStatus, name="startupstatus", create_type=False, values_callable=lambda x: [e.value for e in x]),
        nullable=True,
    )
    to_status: Mapped[StartupStatus] = mapped_column(
        SAEnum(StartupStatus, name="startupstatus", create_type=False, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    changed_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    startup: Mapped["Startup"] = relationship("Startup", back_populates="status_changes")
