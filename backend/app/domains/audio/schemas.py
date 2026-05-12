"""Pydantic schemas for the audio domain API."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, List, Optional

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
# Session list schemas (projects-asmk)
# ---------------------------------------------------------------------------

class AudioSessionListItem(BaseModel):
    """Compact session row for the sessions list."""
    id: uuid.UUID
    user_id: uuid.UUID
    status: AudioSessionStatus
    title: Optional[str]
    started_at: datetime
    ended_at: Optional[datetime]
    created_at: datetime
    # Computed: true when at least one final transcript exists
    has_transcript: bool

    model_config = {"from_attributes": True}


class AudioSessionListOut(BaseModel):
    total: int
    data: List[AudioSessionListItem]


# ---------------------------------------------------------------------------
# Transcript / playback schemas (projects-asmk)
# ---------------------------------------------------------------------------

class WordTimestamp(BaseModel):
    word: str
    start: float
    end: float


class TranscriptSegmentOut(BaseModel):
    """One partial or final transcript row with timing."""
    id: uuid.UUID
    text: str
    is_final: bool
    chunk_sequence: Optional[int]
    start_time: Optional[float]
    end_time: Optional[float]
    word_timestamps: Optional[List[Any]]  # list of {word, start, end}
    created_at: datetime

    model_config = {"from_attributes": True}


class SessionTranscriptOut(BaseModel):
    session_id: uuid.UUID
    segments: List[TranscriptSegmentOut]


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


# ---------------------------------------------------------------------------
# Utterance / structured-transcript schemas (projects-cynn)
# ---------------------------------------------------------------------------

class UtteranceOut(BaseModel):
    """One diarized utterance from the Gemini batch STT output."""
    idx: int
    speaker_id: str
    speaker_name: Optional[str]
    start_ms: int
    end_ms: int
    text: str
    language: Optional[str]


class SessionUtterancesOut(BaseModel):
    """Structured transcript for the reviewer UI."""
    session_id: uuid.UUID
    model_name: Optional[str]
    language_hint: Optional[str]
    utterances: List[UtteranceOut]


# ---------------------------------------------------------------------------
# Extended approve schema (projects-thtc)
# ---------------------------------------------------------------------------

class AiTaskCandidateApproveV2(BaseModel):
    """Approve body extended with assignee_user_id override and segment fields."""
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    assignee_role: Optional[str] = Field(None, max_length=255)
    assignee_user_id: Optional[uuid.UUID] = Field(None, description="Override suggested_assignee_id")
    deadline_raw: Optional[str] = Field(None, max_length=100)
    priority: Optional[str] = Field(None, pattern="^(low|medium|high)$")


class AiTaskCandidateOutV2(BaseModel):
    """Extended candidate response with segment fields."""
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
    # New Gemini migration fields
    segment_start_ms: Optional[int]
    segment_end_ms: Optional[int]
    assignee_name_hint: Optional[str]
    suggested_assignee_id: Optional[uuid.UUID]
    created_at: datetime

    model_config = {"from_attributes": True}
