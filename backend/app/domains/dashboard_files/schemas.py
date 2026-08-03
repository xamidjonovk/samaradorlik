from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.domains.dashboard_files.models import DashboardPeriod, SubmissionStatus


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class CategoryOut(BaseModel):
    id: UUID
    name: str
    created_at: datetime

    model_config = {"from_attributes": True}


class SubmissionOut(BaseModel):
    id: UUID
    item_id: UUID
    title: str
    filename: str
    size_bytes: int
    user_prompt: Optional[str] = None
    summary_text: Optional[str] = None
    ai_error: Optional[str] = None
    status: SubmissionStatus
    author_id: UUID
    author_name: Optional[str] = None
    approved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DashboardItemOut(BaseModel):
    id: UUID
    title: str
    category_id: Optional[UUID] = None
    category_name: Optional[str] = None
    assignee_id: UUID
    assignee_name: Optional[str] = None
    period: DashboardPeriod
    prompt_text: str
    has_template: bool = False
    template_filename: Optional[str] = None
    is_active: bool = True
    next_notify_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    submission_count: int = 0
    #: Newest submission for the current cycle — what the employee is working on.
    latest: Optional[SubmissionOut] = None

    model_config = {"from_attributes": True}


class DashboardItemUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    # `category_id` is genuinely nullable: sending null clears the category.
    # Pydantic cannot tell "absent" from "null" on Optional alone, so the router
    # reads model_fields_set to decide whether the caller meant to clear it.
    category_id: Optional[UUID] = None
    assignee_id: Optional[UUID] = None
    period: Optional[DashboardPeriod] = None
    prompt_text: Optional[str] = Field(default=None, min_length=1)
    is_active: Optional[bool] = None


class SubmissionUpdate(BaseModel):
    summary_text: str = Field(min_length=1)


class SummaryTicketOut(BaseModel):
    """One approved summary as rendered on the dashboard."""

    id: UUID
    item_id: UUID
    title: str
    summary_text: str
    category_id: Optional[UUID] = None
    category_name: Optional[str] = None
    author_id: UUID
    author_name: Optional[str] = None
    approved_at: Optional[datetime] = None
    #: The sheet this summary was derived from — downloadable from the ticket.
    filename: Optional[str] = None
    size_bytes: int = 0
    #: When the employee uploaded that sheet. Distinct from `approved_at`: the
    #: summary can be edited and approved days after the upload.
    uploaded_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class TicketCategoryOut(BaseModel):
    """A dashboard tile: one category and how many approved summaries it holds.

    `id` is null for the uncategorised bucket, which is a real grouping here —
    an item without a category still produces summaries someone must reach.
    """

    id: Optional[UUID] = None
    name: str
    ticket_count: int = 0


class SummaryTicketPage(BaseModel):
    categories: List[CategoryOut] = []
    tickets: List[SummaryTicketOut] = []
