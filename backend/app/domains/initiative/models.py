"""Initiative bounded context — ORM models.

Owns the Initiative aggregate: Initiative + files, shares, status_changes.
STATUS_TRANSITIONS guards every status mutation (forward-only by default;
super_admin bypass handled in service layer).

Creator's department is snapshotted at creation time via department_id.
Approval is restricted to the department head of that department.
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
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.db.session import Base


class InitiativeStatus(str, enum.Enum):
    DRAFT = "draft"
    NEW = "new"
    APPROVED = "approved"
    REJECTED = "rejected"


# Forward-only state machine. super_admin bypass is enforced in the service layer.
# rejected → draft is allowed so creators can revise and resubmit.
STATUS_TRANSITIONS: dict[InitiativeStatus, list[InitiativeStatus]] = {
    InitiativeStatus.DRAFT: [InitiativeStatus.NEW],
    InitiativeStatus.NEW: [InitiativeStatus.APPROVED, InitiativeStatus.REJECTED],
    InitiativeStatus.APPROVED: [],
    InitiativeStatus.REJECTED: [InitiativeStatus.DRAFT],
}

# Per-MIME size limits (bytes). Do NOT use the shared MAX_UPLOAD_BYTES.
INITIATIVE_FILE_LIMITS = {
    "pdf":   100 * 1024 * 1024,   # 100 MB
    "image":  20 * 1024 * 1024,   #  20 MB
    "video": 500 * 1024 * 1024,   # 500 MB
}


def _enum_values(x):
    return [e.value for e in x]


class Initiative(Base):
    __tablename__ = "initiatives"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[InitiativeStatus] = mapped_column(
        SAEnum(
            InitiativeStatus,
            name="initiativestatus",
            create_type=False,
            values_callable=_enum_values,
        ),
        nullable=False,
        default=InitiativeStatus.DRAFT,
        server_default="draft",
        index=True,
    )
    creator_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    # Snapshot of creator's department at submission time — used for dept-head resolution.
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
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

    files: Mapped[list["InitiativeFile"]] = relationship(
        "InitiativeFile", back_populates="initiative", cascade="all, delete-orphan"
    )
    shares: Mapped[list["InitiativeShare"]] = relationship(
        "InitiativeShare", back_populates="initiative", cascade="all, delete-orphan"
    )
    status_changes: Mapped[list["InitiativeStatusChange"]] = relationship(
        "InitiativeStatusChange",
        back_populates="initiative",
        cascade="all, delete-orphan",
        order_by="InitiativeStatusChange.created_at",
    )


class InitiativeFile(Base):
    __tablename__ = "initiative_files"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    initiative_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("initiatives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    minio_key: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    initiative: Mapped["Initiative"] = relationship("Initiative", back_populates="files")


class InitiativeShare(Base):
    """Read-only visibility grant after initiative is approved."""

    __tablename__ = "initiative_shares"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    initiative_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("initiatives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Exactly one of target_department_id or target_user_id must be set.
    target_department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    target_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    shared_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    shared_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    initiative: Mapped["Initiative"] = relationship("Initiative", back_populates="shares")


class InitiativeStatusChange(Base):
    """Audit log for every status transition — feeds KPI trend data."""

    __tablename__ = "initiative_status_changes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    initiative_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("initiatives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_status: Mapped[InitiativeStatus | None] = mapped_column(
        SAEnum(
            InitiativeStatus,
            name="initiativestatus",
            create_type=False,
            values_callable=_enum_values,
        ),
        nullable=True,
    )
    to_status: Mapped[InitiativeStatus] = mapped_column(
        SAEnum(
            InitiativeStatus,
            name="initiativestatus",
            create_type=False,
            values_callable=_enum_values,
        ),
        nullable=False,
    )
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    initiative: Mapped["Initiative"] = relationship(
        "Initiative", back_populates="status_changes"
    )
