from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel

from app.domains.blockers.models import BlockerStatus, BlockerType


class BlockerCreate(BaseModel):
    task_id: UUID
    type: BlockerType
    description: str
    pause_deadline: bool = True


class BlockerOut(BaseModel):
    id: UUID
    task_id: UUID
    type: BlockerType
    description: str
    status: BlockerStatus
    reporter_id: Optional[UUID] = None
    resolver_id: Optional[UUID] = None
    source_task_id: Optional[UUID] = None
    paused_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    paused_minutes: int
    created_at: datetime

    model_config = {"from_attributes": True}
