"""Initiative domain — Pydantic v2 schemas.

Mirrors startups shape: Create/Update/Out/ListItem+ListResponse split.
"""
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel

from app.domains.initiative.models import InitiativeStatus


# ---------------------------------------------------------------------------
# Sub-resource: files
# ---------------------------------------------------------------------------

class InitiativeFileOut(BaseModel):
    id: UUID
    initiative_id: UUID
    filename: str
    size_bytes: int
    content_type: str
    uploaded_by: UUID
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Sub-resource: shares
# ---------------------------------------------------------------------------

class InitiativeShareOut(BaseModel):
    id: UUID
    initiative_id: UUID
    target_department_id: Optional[UUID] = None
    target_user_id: Optional[UUID] = None
    shared_by: UUID
    shared_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Sub-resource: status changes / timeline
# ---------------------------------------------------------------------------

class InitiativeStatusChangeOut(BaseModel):
    id: UUID
    initiative_id: UUID
    from_status: Optional[InitiativeStatus] = None
    to_status: InitiativeStatus
    actor_user_id: UUID
    reason: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Initiative create / update
# ---------------------------------------------------------------------------

class InitiativeCreate(BaseModel):
    title: str
    body: str


class InitiativeUpdate(BaseModel):
    title: Optional[str] = None
    body: Optional[str] = None


# ---------------------------------------------------------------------------
# Decide (approve / reject) body
# ---------------------------------------------------------------------------

class InitiativeDecide(BaseModel):
    decision: InitiativeStatus   # must be APPROVED or REJECTED
    reason: Optional[str] = None


# ---------------------------------------------------------------------------
# Share body
# ---------------------------------------------------------------------------

class InitiativeShareRequest(BaseModel):
    department_ids: list[UUID] = []
    user_ids: list[UUID] = []


# ---------------------------------------------------------------------------
# List-view shape (truncated body, counts)
# ---------------------------------------------------------------------------

class InitiativeListItem(BaseModel):
    id: UUID
    title: str
    body_preview: str           # first 200 chars of body
    status: InitiativeStatus
    creator_user_id: UUID
    department_id: Optional[UUID] = None
    file_count: int
    created_at: datetime
    updated_at: datetime
    # True when surfaced via a share (recipient/dept) rather than authored by me.
    is_shared: bool = False

    model_config = {"from_attributes": True}


class InitiativeListResponse(BaseModel):
    items: list[InitiativeListItem]
    total: int
    limit: int
    offset: int


# ---------------------------------------------------------------------------
# Detail shape (full arrays)
# ---------------------------------------------------------------------------

class InitiativeOut(BaseModel):
    id: UUID
    title: str
    body: str
    status: InitiativeStatus
    creator_user_id: UUID
    department_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime
    deleted_at: Optional[datetime] = None
    files: list[InitiativeFileOut] = []
    shares: list[InitiativeShareOut] = []
    status_changes: list[InitiativeStatusChangeOut] = []

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# KPI response
# ---------------------------------------------------------------------------

class InitiativeMonthBucket(BaseModel):
    year: int
    month: int
    count: int


class InitiativeKPIOut(BaseModel):
    user_id: UUID
    total: int
    by_status: dict[str, int]
    approval_rate: float          # approved / (approved + rejected); 0.0 if none
    monthly_trend: list[InitiativeMonthBucket]
