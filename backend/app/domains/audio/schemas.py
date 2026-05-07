"""Pydantic schemas for the audio domain API."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.domains.audio.models import AudioChunkStatus, AudioSessionStatus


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
