"""Pydantic schemas for the audio domain API."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.domains.audio.models import AiTaskCandidateStatus, AudioChunkStatus, AudioSessionStatus


# ---------------------------------------------------------------------------
# Session schemas
# ---------------------------------------------------------------------------

class AudioSessionCreate(BaseModel):
    title: Optional[str] = Field(None, max_length=255, description="Human-readable label for this recording session")


class AudioSessionOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    status: AudioSessionStatus
    title: Optional[str]
    started_at: datetime
    ended_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Chunk schemas
# ---------------------------------------------------------------------------

class ChunkACK(BaseModel):
    """Returned to the browser only after Kafka commit succeeds."""
    chunk_id: uuid.UUID
    session_id: uuid.UUID
    sequence: int
    minio_key: str
    status: AudioChunkStatus


# ---------------------------------------------------------------------------
# Session end schema
# ---------------------------------------------------------------------------

class AudioSessionEndOut(BaseModel):
    id: uuid.UUID
    status: AudioSessionStatus
    ended_at: Optional[datetime]

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# AI task candidate schemas (projects-bhvq)
# ---------------------------------------------------------------------------

class AiTaskCandidateOut(BaseModel):
    """Read projection for one AI-extracted task candidate."""
    id: uuid.UUID
    session_id: Optional[uuid.UUID]
    transcript_id: Optional[uuid.UUID]
    created_by: uuid.UUID
    title: str
    description: Optional[str]
    assignee_role: Optional[str]
    deadline_raw: Optional[str]
    priority: str
    status: AiTaskCandidateStatus
    reviewed_by: Optional[uuid.UUID]
    reviewed_at: Optional[datetime]
    rejection_reason: Optional[str]
    task_id: Optional[uuid.UUID]
    created_at: datetime

    model_config = {"from_attributes": True}


class AiTaskCandidateListOut(BaseModel):
    total: int
    data: List[AiTaskCandidateOut]


class AiTaskCandidateApprove(BaseModel):
    """Optional edits the reviewer can apply before approval."""
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    assignee_role: Optional[str] = Field(None, max_length=255)
    deadline_raw: Optional[str] = Field(None, max_length=100)
    priority: Optional[str] = Field(None, pattern="^(low|medium|high)$")


class AiTaskCandidateReject(BaseModel):
    reason: str = Field(..., min_length=1, max_length=2000)
