from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.task_history_grant import GranteeType


class TaskHistoryEntryOut(BaseModel):
    id: UUID
    action: str
    old_data: Optional[dict[str, Any]] = None
    new_data: Optional[dict[str, Any]] = None
    user_id: Optional[UUID] = None
    user_email: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class TaskHistoryCanViewOut(BaseModel):
    can_view: bool
    is_admin: bool


class TaskHistoryGrantCreate(BaseModel):
    grantee_type: GranteeType
    grantee_id: str = Field(min_length=1, max_length=255)


class TaskHistoryGrantOut(BaseModel):
    id: UUID
    task_id: UUID
    grantee_type: GranteeType
    grantee_id: str
    granted_by: UUID
    granter_email: Optional[str] = None
    granter_name: Optional[str] = None
    granted_at: datetime

    model_config = {"from_attributes": True}
