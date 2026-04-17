from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from uuid import UUID


class DepartmentCreate(BaseModel):
    name: str
    code: Optional[str] = None
    parent_id: Optional[UUID] = None
    head_id: Optional[UUID] = None


class DepartmentUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    parent_id: Optional[UUID] = None
    head_id: Optional[UUID] = None


class DepartmentOut(BaseModel):
    id: UUID
    name: str
    code: Optional[str] = None
    parent_id: Optional[UUID] = None
    head_id: Optional[UUID] = None
    created_at: datetime
    member_count: int = 0

    model_config = {"from_attributes": True}


class DepartmentTree(DepartmentOut):
    children: List["DepartmentTree"] = []
