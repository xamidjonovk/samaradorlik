"""AI domain — response schemas (read-only endpoints, no request bodies)."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.domains.tasks.models import TaskPriority, TaskStatus


class AssigneeRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    full_name: str
    username: str


class TaskBrief(BaseModel):
    """Compact task representation used in all AI endpoints."""
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    status: TaskStatus
    priority: TaskPriority
    deadline: Optional[datetime]
    department_id: Optional[UUID]
    created_at: datetime
    updated_at: datetime


class RiskTaskOut(TaskBrief):
    """High-risk task (deadline < 24h, not IN_REVIEW)."""
    hours_until_deadline: float


class HiddenBlockerOut(TaskBrief):
    """Task silently stuck with no recent activity."""
    hours_since_update: float


class ReassignmentSuggestionOut(BaseModel):
    user_id: UUID
    username: str
    full_name: str
    department_id: Optional[UUID]
    active_task_count: int
    delayed_task_count: int
    reasons: list[str]
    task_ids: list[UUID]


class PrioritizedTaskOut(TaskBrief):
    """Task in the prioritized list, carries escalation flag."""
    is_escalated: bool


class VoiceAskOut(BaseModel):
    """Ovozli savolga javob — POST /ai/voice-ask.

    `transcript` — audiodan aniqlangan savol matni (UI da ko'rsatiladi),
    `answer` — brauzer ovoz bilan o'qiydigan o'zbekcha javob.
    """

    transcript: str
    answer: str
