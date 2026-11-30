from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field


DEFAULT_SCOPE = "kanban"


class SavedViewCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    scope: str = Field(default=DEFAULT_SCOPE, min_length=1, max_length=32)
    config: dict[str, Any] = Field(default_factory=dict)


class SavedViewUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    config: Optional[dict[str, Any]] = None


class SavedViewOut(BaseModel):
    id: UUID
    user_id: UUID
    scope: str
    name: str
    config: dict[str, Any]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
