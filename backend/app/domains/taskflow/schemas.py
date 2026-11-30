from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.shared.core.rbac import Role


class TaskFlowRuleBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    scope_role: Optional[Role] = None
    scope_department_id: Optional[UUID] = None
    min_level: int = Field(default=1, ge=1, le=9)
    max_level: int = Field(default=9, ge=1, le=9)
    allow_cross_dept: bool = False
    allow_assign_creator: bool = False
    enabled: bool = True
    priority: int = Field(default=100, ge=0)

    @model_validator(mode="after")
    def _band(self):
        if self.min_level > self.max_level:
            raise ValueError("min_level must be ≤ max_level")
        return self


class TaskFlowRuleCreate(TaskFlowRuleBase):
    pass


class TaskFlowRuleUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    scope_role: Optional[Role] = None
    scope_department_id: Optional[UUID] = None
    min_level: Optional[int] = Field(default=None, ge=1, le=9)
    max_level: Optional[int] = Field(default=None, ge=1, le=9)
    allow_cross_dept: Optional[bool] = None
    allow_assign_creator: Optional[bool] = None
    enabled: Optional[bool] = None
    priority: Optional[int] = Field(default=None, ge=0)


class TaskFlowRuleOut(TaskFlowRuleBase):
    id: UUID
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
