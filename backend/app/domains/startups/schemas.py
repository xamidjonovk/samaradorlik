"""Startups domain — Pydantic v2 schemas."""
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
    uploaded_by: UUID
    filename: str
    size_bytes: int
    content_type: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Sub-resource: members
# ---------------------------------------------------------------------------

class StartupMemberCreate(BaseModel):
    user_id: UUID
    role_label: str
    bio: Optional[str] = None


class StartupMemberUpdate(BaseModel):
    role_label: Optional[str] = None
    bio: Optional[str] = None


class UserSummary(BaseModel):
    """Minimal user shape embedded in member/list responses."""
    id: UUID
    full_name: str
    role: str

    model_config = {"from_attributes": True}


class StartupMemberOut(BaseModel):
    id: UUID
    startup_id: UUID
    user_id: UUID
    role_label: str
    bio: Optional[str] = None
    created_at: datetime
    user: Optional[UserSummary] = None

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
    changed_by: UUID
    note: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Startup create / update
# ---------------------------------------------------------------------------

class StartupCreate(BaseModel):
    title: str
    idea: str
    department_id: Optional[UUID] = None
    initial_links: list[StartupLinkCreate] = []
    initial_members: list[StartupMemberCreate] = []


class StartupUpdate(BaseModel):
    title: Optional[str] = None
    idea: Optional[str] = None
    department_id: Optional[UUID] = None


# ---------------------------------------------------------------------------
# List-view shape (truncated idea, counts, member previews)
# ---------------------------------------------------------------------------

class StartupListItem(BaseModel):
    id: UUID
    title: str
    idea_preview: str          # first 200 chars of idea
    status: StartupStatus
    department_id: Optional[UUID] = None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    link_count: int
    file_count: int
    member_count: int
    member_previews: list[UserSummary]   # first 4 members

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Detail shape (full arrays)
# ---------------------------------------------------------------------------

class StartupOut(BaseModel):
    id: UUID
    title: str
    idea: str
    status: StartupStatus
    department_id: Optional[UUID] = None
    created_by: UUID
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None
    links: list[StartupLinkOut] = []
    files: list[StartupFileOut] = []
    members: list[StartupMemberOut] = []
    status_changes: list[StartupStatusChangeOut] = []

    model_config = {"from_attributes": True}
