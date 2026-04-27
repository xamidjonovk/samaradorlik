from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.domains.deadline_requests.models import DeadlineRequestStatus


class DeadlineRequestCreate(BaseModel):
    new_deadline: datetime
    reason: str = Field(min_length=3, max_length=2000)

    @field_validator("new_deadline")
    @classmethod
    def _future(cls, v: datetime) -> datetime:
        dl = v if v.tzinfo else v.replace(tzinfo=timezone.utc)
        if dl <= datetime.now(timezone.utc):
            raise ValueError("new_deadline must be in the future")
        return dl


class DeadlineRequestDecision(BaseModel):
    decision_reason: Optional[str] = Field(default=None, max_length=2000)


class DeadlineRequestOut(BaseModel):
    id: UUID
    task_id: UUID
    proposer_id: UUID
    approver_id: Optional[UUID] = None
    old_deadline: Optional[datetime] = None
    new_deadline: datetime
    reason: str
    status: DeadlineRequestStatus
    decision_reason: Optional[str] = None
    created_at: datetime
    decided_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
