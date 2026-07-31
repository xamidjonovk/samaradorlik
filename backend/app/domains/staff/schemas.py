from __future__ import annotations

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict


class StaffMember(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    job_title: str | None = None
    role: str
    avatar_key: str | None = None
    is_dept_head: bool = False
    reports: list["StaffMember"] = []


class StaffDeptNode(BaseModel):
    id: uuid.UUID
    name: str
    code: str | None = None
    parent_id: uuid.UUID | None = None
    member_count: int = 0
    heads: list[StaffMember] = []
    children: list["StaffDeptNode"] = []


class StaffTreeResponse(BaseModel):
    scope: Literal["all", "department"]
    roots: list[StaffDeptNode] = []


class ActivityDay(BaseModel):
    day: date
    score: int
    count: int
    breakdown: dict[str, int] = {}


class ActivitySeries(BaseModel):
    user_id: uuid.UUID | None = None
    dept_id: uuid.UUID | None = None
    date_from: date
    date_to: date
    days: list[ActivityDay] = []
    total_score: int = 0


class ManagerAssignRequest(BaseModel):
    manager_id: uuid.UUID | None = None


StaffMember.model_rebuild()
StaffDeptNode.model_rebuild()
