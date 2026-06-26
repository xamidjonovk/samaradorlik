# -*- coding: utf-8 -*-
"""Virtual office Pydantic sxemalari."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class MemberOut(BaseModel):
    id: str
    full_name: str
    role: str
    level: int
    username: str
    department_id: Optional[str] = None
    department_name: Optional[str] = None
    has_department_view: bool = False


class OfficeOut(BaseModel):
    scope: str
    owner: MemberOut
    members: list[MemberOut]


class DeptStructureOut(BaseModel):
    department: dict
    head: Optional[MemberOut] = None
    members: list[MemberOut] = []
    children: list[dict] = []


class ChatRequest(BaseModel):
    text: str


class VoTaskOut(BaseModel):
    id: str
    title: str
    description: Optional[str] = None
    priority: str
    assignee_id: Optional[str] = None
    assignee_name: Optional[str] = None
    deadline: Optional[datetime] = None


class SessionOut(BaseModel):
    id: str
    source_type: str
    status: str
    transcript: Optional[str] = None
    summary: Optional[str] = None
    error_message: Optional[str] = None
    messages: list[Any] = []
    tasks: list[VoTaskOut] = []
    created_at: Optional[datetime] = None


class SessionListItem(BaseModel):
    id: str
    source_type: str
    status: str
    summary: Optional[str] = None
    task_count: int = 0
    created_at: Optional[datetime] = None
