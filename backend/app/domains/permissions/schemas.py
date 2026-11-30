"""Pydantic schemas for the permissions domain."""
from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

class PermissionOut(BaseModel):
    key: str
    category: str
    label_uz: str
    label_ru: str
    label_en: str
    description: Optional[str] = None
    is_system: bool

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Role matrix
# ---------------------------------------------------------------------------

class RoleMatrixOut(BaseModel):
    """Map of role value → list of permission keys."""
    roles: dict[str, list[str]]


class RolePermissionUpdate(BaseModel):
    keys: list[str]


# ---------------------------------------------------------------------------
# User overrides
# ---------------------------------------------------------------------------

class UserOverrideItem(BaseModel):
    key: str
    allow: bool
    reason: Optional[str] = None
    granted_at: Optional[datetime] = None
    granted_by_user_id: Optional[UUID] = None

    model_config = {"from_attributes": True}


class UserPermissionDetail(BaseModel):
    """Full picture for a single user."""
    role_defaults: list[str]
    overrides: list[UserOverrideItem]
    effective: list[str]


class UserOverridesUpdate(BaseModel):
    overrides: list[UserOverrideItem]


# ---------------------------------------------------------------------------
# /me
# ---------------------------------------------------------------------------

class MyPermissionsOut(BaseModel):
    permissions: list[str]


# ---------------------------------------------------------------------------
# Department overrides
# ---------------------------------------------------------------------------

class DepartmentOverrideItem(BaseModel):
    key: str
    allow: bool
    reason: Optional[str] = None
    granted_at: Optional[datetime] = None
    granted_by_user_id: Optional[UUID] = None

    model_config = {"from_attributes": True}


class DepartmentPermissionDetail(BaseModel):
    """Overrides configured on a single department."""
    department_id: UUID
    department_name: str
    overrides: list[DepartmentOverrideItem]


class DepartmentOverridesUpdate(BaseModel):
    overrides: list[DepartmentOverrideItem]


# ---------------------------------------------------------------------------
# Navigation
# ---------------------------------------------------------------------------

class MyNavOut(BaseModel):
    """Sidebar modules the current user may see, in sidebar order."""
    nav_keys: list[str]
    landing_href: Optional[str] = None
