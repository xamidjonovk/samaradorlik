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

class TranscriptSegmentOut(BaseModel):
    """Minimal transcript row — text only, used by legacy /transcript endpoint."""
    id: uuid.UUID
    text: str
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
    assignee_name_hint: Optional[str] = None
    suggested_assignee_id: Optional[uuid.UUID] = None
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


class SentimentFlagOut(BaseModel):
    """One sentiment/urgency signal detected in the transcript (projects-q8ro)."""
    type: str  # "urgent" | "blocked" | "conflict"
    summary: str
    segment_start_ms: Optional[int] = None
    segment_end_ms: Optional[int] = None


class SessionUtterancesOut(BaseModel):
    """Structured transcript for the reviewer UI."""
    session_id: uuid.UUID
    model_name: Optional[str]
    language_hint: Optional[str]
    utterances: List[UtteranceOut]
    # Sentiment / urgency analysis (projects-q8ro) — None when not yet analysed
    flags: Optional[List[SentimentFlagOut]] = None
    action_density: Optional[float] = Field(
        None,
        description="Fraction 0.0–1.0 of meeting with task-generating discussion",
    )


# ---------------------------------------------------------------------------
# Extended approve schema (projects-thtc)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Meeting template schemas (projects-asi3)
# ---------------------------------------------------------------------------

class MeetingTemplateCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    meeting_type: str = Field("custom", max_length=100)
    expected_participants: Optional[List[Any]] = None
    agenda_structure: Optional[str] = None
    typical_task_types: Optional[List[Any]] = None


class MeetingTemplateOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    meeting_type: str
    expected_participants: Optional[List[Any]]
    agenda_structure: Optional[str]
    typical_task_types: Optional[List[Any]]
    created_at: datetime

    model_config = {"from_attributes": True}


class MeetingTemplateListOut(BaseModel):
    total: int
    data: List[MeetingTemplateOut]


class SessionTagTemplateBody(BaseModel):
    """Body for tagging/untagging a session with a template."""
    template_id: Optional[uuid.UUID] = Field(None, description="Set to null to remove template tag")


class SpeakerMappingItem(BaseModel):
    """One speaker_id → user resolution."""
    speaker_id: str = Field(..., description="e.g. 'Speaker 1'")
    user_id: Optional[uuid.UUID] = Field(None, description="Resolved system user; null for unnamed guest")
    custom_name: Optional[str] = Field(None, max_length=255, description="Free-text name when no user_id")


class SpeakerMappingBody(BaseModel):
    mappings: List[SpeakerMappingItem]


class SpeakerMappingOut(BaseModel):
    session_id: uuid.UUID
    updated_utterances: int


# ---------------------------------------------------------------------------
# Admin org-wide recording monitor (projects-qw31)
# ---------------------------------------------------------------------------

class ActiveSessionUserInfo(BaseModel):
    """Minimal user snapshot embedded in active session monitor rows."""
    id: uuid.UUID
    full_name: str
    username: str
    department_id: Optional[uuid.UUID]
    department_name: Optional[str]


class ActiveSessionRow(BaseModel):
    """One active (RECORDING) session row for the admin monitor."""
    session_id: uuid.UUID
    title: Optional[str]
    started_at: datetime
    duration_seconds: int
    last_heartbeat_at: Optional[datetime]
    user: ActiveSessionUserInfo
    candidate_count: int
    # Latest utterance text (partial transcript feed)
    latest_utterance: Optional[str]


class ActiveSessionListOut(BaseModel):
    total: int
    data: list[ActiveSessionRow]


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
