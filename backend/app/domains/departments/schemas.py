from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class DepartmentCreate(BaseModel):
    name: str
    code: Optional[str] = None
    parent_id: Optional[UUID] = None
    head_id: Optional[UUID] = None
    office_view_depth: Optional[int] = Field(default=None, ge=0)


class DepartmentUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    parent_id: Optional[UUID] = None
    head_id: Optional[UUID] = None
    office_view_depth: Optional[int] = Field(default=None, ge=0)


class DepartmentOut(BaseModel):
    id: UUID
    name: str
    code: Optional[str] = None
    parent_id: Optional[UUID] = None
    head_id: Optional[UUID] = None
    office_view_depth: Optional[int] = None
    created_at: datetime
    member_count: int = 0

    model_config = {"from_attributes": True}


class DepartmentTree(DepartmentOut):
    children: List["DepartmentTree"] = []
