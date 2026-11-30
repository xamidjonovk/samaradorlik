from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class TaskSourceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name cannot be empty")
        return v


class TaskSourceUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        v = v.strip()
        if not v:
            raise ValueError("name cannot be empty")
        return v


class TaskSourceOut(BaseModel):
    id: UUID
    name: str
    sort_order: int = 0
    created_at: datetime
    task_count: int = 0

    model_config = {"from_attributes": True}


class TaskSourceReorder(BaseModel):
    """Full ordered list of source ids — index in the list becomes sort_order.

    Sending the whole list (rather than a single moved id) keeps the write
    idempotent and immune to the client and server disagreeing about how many
    sources exist.
    """

    ids: list[UUID] = Field(min_length=1)
