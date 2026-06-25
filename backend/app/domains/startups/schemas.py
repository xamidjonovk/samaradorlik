"""Startups domain — Pydantic v2 schemas.

Startup module is decoupled from users/departments. Members are free-text names.
No user FKs are stored; auth is still required on write endpoints.
"""
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, HttpUrl

from app.domains.startups.models import StartupStatus


# ---------------------------------------------------------------------------
# Sub-resource: links
# ---------------------------------------------------------------------------

class StartupLinkCreate(BaseModel):
    url: HttpUrl
    label: Optional[str] = None


class StartupLinkOut(BaseModel):
    id: UUID
    startup_id: UUID
    url: str
    label: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Sub-resource: files
# ---------------------------------------------------------------------------

class StartupFileOut(BaseModel):
    id: UUID
    startup_id: UUID
    filename: str
    size_bytes: int
    content_type: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Sub-resource: members
# ---------------------------------------------------------------------------

class StartupMemberCreate(BaseModel):
    name: str
    role_label: str
    bio: Optional[str] = None


class StartupMemberUpdate(BaseModel):
    role_label: Optional[str] = None
    bio: Optional[str] = None


class StartupMemberOut(BaseModel):
    id: UUID
    startup_id: UUID
    name: str
    role_label: str
    bio: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Sub-resource: status changes / timeline
# ---------------------------------------------------------------------------

class StartupStatusUpdate(BaseModel):
    to_status: StartupStatus
    note: Optional[str] = None


class StartupStatusChangeOut(BaseModel):
    id: UUID
    startup_id: UUID
    from_status: Optional[StartupStatus] = None
    to_status: StartupStatus
    note: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Startup create / update
# ---------------------------------------------------------------------------

class StartupCreate(BaseModel):
    title: str
    idea: str
    district_id: UUID  # REQUIRED on create; enforced here, DB column is nullable
    status: StartupStatus = StartupStatus.IDEA
    initial_links: list[StartupLinkCreate] = []
    initial_members: list[StartupMemberCreate] = []


class StartupUpdate(BaseModel):
    title: Optional[str] = None
    idea: Optional[str] = None
    district_id: Optional[UUID] = None


# ---------------------------------------------------------------------------
# List-view shape (truncated idea, counts, member name previews)
# ---------------------------------------------------------------------------

class MemberNamePreview(BaseModel):
    """Minimal member shape for list previews."""
    name: str
    role_label: str

    model_config = {"from_attributes": True}


class StartupListItem(BaseModel):
    id: UUID
    title: str
    idea_preview: str          # first 200 chars of idea
    status: StartupStatus
    created_at: datetime
    updated_at: datetime
    link_count: int
    file_count: int
    member_count: int
    member_previews: list[MemberNamePreview]   # first 4 members
    district_id: Optional[UUID] = None
    district_name: Optional[str] = None

    model_config = {"from_attributes": True}


class StartupListResponse(BaseModel):
    items: list[StartupListItem]
    total: int
    limit: int
    offset: int


# ---------------------------------------------------------------------------
# Detail shape (full arrays)
# ---------------------------------------------------------------------------

class StartupOut(BaseModel):
    id: UUID
    title: str
    idea: str
    status: StartupStatus
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None
    district_id: Optional[UUID] = None
    district_name: Optional[str] = None
    links: list[StartupLinkOut] = []
    files: list[StartupFileOut] = []
    members: list[StartupMemberOut] = []
    status_changes: list[StartupStatusChangeOut] = []

    model_config = {"from_attributes": True}
