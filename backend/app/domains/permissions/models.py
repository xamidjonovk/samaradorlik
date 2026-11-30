import uuid
from datetime import datetime
from sqlalchemy import String, ForeignKey, DateTime, Text, Boolean, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID

from app.shared.db.session import Base


class PermissionCatalog(Base):
    """Catalog of all permission keys known to the system."""
    __tablename__ = "permissions"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    label_uz: Mapped[str] = mapped_column(String(128), nullable=False)
    label_ru: Mapped[str] = mapped_column(String(128), nullable=False)
    label_en: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )

    role_permissions: Mapped[list["RolePermission"]] = relationship(
        "RolePermission", back_populates="permission", cascade="all, delete-orphan"
    )
    user_overrides: Mapped[list["UserPermissionOverride"]] = relationship(
        "UserPermissionOverride", back_populates="permission", cascade="all, delete-orphan"
    )


class RolePermission(Base):
    """Role → permission mapping (replaces static ROLE_PERMISSIONS dict)."""
    __tablename__ = "role_permissions"

    role: Mapped[str] = mapped_column(String(32), nullable=False, primary_key=True)
    permission_key: Mapped[str] = mapped_column(
        String(64), ForeignKey("permissions.key", ondelete="CASCADE"), nullable=False, primary_key=True
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )
    granted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    permission: Mapped["PermissionCatalog"] = relationship("PermissionCatalog", back_populates="role_permissions")
    granted_by: Mapped["User | None"] = relationship("User", foreign_keys=[granted_by_user_id])

    __table_args__ = (
        Index("ix_role_permissions_role", "role"),
    )


class UserPermissionOverride(Base):
    """Per-user grant/deny overrides on top of role defaults."""
    __tablename__ = "user_permission_overrides"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, primary_key=True
    )
    permission_key: Mapped[str] = mapped_column(
        String(64), ForeignKey("permissions.key", ondelete="CASCADE"), nullable=False, primary_key=True
    )
    allow: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )
    granted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
    permission: Mapped["PermissionCatalog"] = relationship("PermissionCatalog", back_populates="user_overrides")
    granted_by: Mapped["User | None"] = relationship("User", foreign_keys=[granted_by_user_id])

    __table_args__ = (
        Index("ix_user_permission_overrides_user", "user_id"),
    )


class DepartmentPermissionOverride(Base):
    """Per-department grant/deny overrides, sitting between role and user.

    Exact department match only — a grant on a parent department does NOT
    flow down to child departments. Admin sets each department explicitly.
    """
    __tablename__ = "department_permission_overrides"

    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="CASCADE"), nullable=False, primary_key=True
    )
    permission_key: Mapped[str] = mapped_column(
        String(64), ForeignKey("permissions.key", ondelete="CASCADE"), nullable=False, primary_key=True
    )
    allow: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=datetime.utcnow
    )
    granted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    department: Mapped["Department"] = relationship("Department", foreign_keys=[department_id])
    permission: Mapped["PermissionCatalog"] = relationship("PermissionCatalog")
    granted_by: Mapped["User | None"] = relationship("User", foreign_keys=[granted_by_user_id])

    __table_args__ = (
        Index("ix_department_permission_overrides_dept", "department_id"),
    )
