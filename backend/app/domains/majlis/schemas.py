"""Majlis — request/response schemas.

The timezone seam lives here. `starts_at_local` is what the browser sends: a
naive Asia/Tashkent wall time, exactly what the user typed. It is converted to
UTC before it ever reaches the ORM. Responses carry aware UTC datetimes and the
frontend renders them back in Tashkent.

Accepting a naive local string rather than an ISO offset is deliberate: the
government client is a single timezone, and an offset supplied by a
misconfigured browser clock is a silent, hard-to-trace wrong meeting time.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.domains.majlis.models import MajlisStatus

#: Single source for the display/entry timezone.
TASHKENT_TZ_NAME = "Asia/Tashkent"

MAX_TITLE_LEN = 255
MAX_DESCRIPTION_LEN = 5000
MAX_LOCATION_LEN = 500


def _to_utc(local_naive: datetime) -> datetime:
    """Interpret a naive datetime as Asia/Tashkent wall time, return UTC."""
    from zoneinfo import ZoneInfo

    if local_naive.tzinfo is not None:
        # An aware value was sent anyway — respect it rather than guess.
        return local_naive.astimezone(timezone.utc)
    return local_naive.replace(tzinfo=ZoneInfo(TASHKENT_TZ_NAME)).astimezone(
        timezone.utc
    )


# ---------------------------------------------------------------------------
# Write
# ---------------------------------------------------------------------------

class MajlisCreate(BaseModel):
    title: str = Field(min_length=1, max_length=MAX_TITLE_LEN)
    description: Optional[str] = Field(default=None, max_length=MAX_DESCRIPTION_LEN)
    #: Xona, manzil yoki onlayn havola. Majburiy emas.
    location: Optional[str] = Field(default=None, max_length=MAX_LOCATION_LEN)
    #: Naive Asia/Tashkent wall time, minute precision.
    starts_at_local: datetime
    duration_minutes: int = Field(default=60, ge=5, le=24 * 60)
    participant_ids: List[UUID] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def _trim_title(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Majlis nomi bo'sh bo'lishi mumkin emas")
        return v

    @field_validator("description")
    @classmethod
    def _trim_description(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        return v or None

    @field_validator("location")
    @classmethod
    def _trim_location(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return v.strip() or None

    @field_validator("participant_ids")
    @classmethod
    def _unique_participants(cls, v: List[UUID]) -> List[UUID]:
        seen: list[UUID] = []
        for uid in v:
            if uid not in seen:
                seen.append(uid)
        return seen

    def starts_at_utc(self) -> datetime:
        return _to_utc(self.starts_at_local)


class MajlisUpdate(BaseModel):
    """Every field optional — only what is sent is changed.

    `participant_ids`/`file_ids_to_remove` being None means "leave alone";
    an empty list means "remove everything".
    """
    title: Optional[str] = Field(default=None, min_length=1, max_length=MAX_TITLE_LEN)
    description: Optional[str] = Field(default=None, max_length=MAX_DESCRIPTION_LEN)
    location: Optional[str] = Field(default=None, max_length=MAX_LOCATION_LEN)
    starts_at_local: Optional[datetime] = None
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=24 * 60)
    participant_ids: Optional[List[UUID]] = None
    file_ids_to_remove: Optional[List[UUID]] = None

    @field_validator("title")
    @classmethod
    def _trim_title(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("Majlis nomi bo'sh bo'lishi mumkin emas")
        return v

    @field_validator("description")
    @classmethod
    def _trim_description(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return v.strip() or None

    @field_validator("location")
    @classmethod
    def _trim_location(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return v.strip() or None

    def starts_at_utc(self) -> Optional[datetime]:
        if self.starts_at_local is None:
            return None
        return _to_utc(self.starts_at_local)


# ---------------------------------------------------------------------------
# Read
# ---------------------------------------------------------------------------

class MajlisParticipantOut(BaseModel):
    user_id: UUID
    full_name: str
    department_id: Optional[UUID] = None
    job_title: Optional[str] = None
    telegram_linked: bool = False
    #: sent | not_linked | quiet_hours | user_muted | policy_disabled |
    #: not_configured | failed | None (not attempted yet)
    notice_status: Optional[str] = None
    notice_sent_at: Optional[datetime] = None
    reminder_sent_at: Optional[datetime] = None


class MajlisFileOut(BaseModel):
    id: UUID
    filename: str
    content_type: str
    size_bytes: int

    model_config = {"from_attributes": True}


class MajlisListItemOut(BaseModel):
    """One row in a day list — deliberately light."""
    id: UUID
    title: str
    location: Optional[str] = None
    starts_at: datetime            # aware UTC
    duration_minutes: int
    status: MajlisStatus
    creator_id: UUID
    creator_name: Optional[str] = None
    participant_count: int = 0
    file_count: int = 0
    #: Tugagan yoki bekor qilingan. Serverda hisoblanadi — brauzer soati
    #: noto'g'ri bo'lsa ham kalendar belgisi va ro'yxat bir xil javob beradi.
    closed: bool = False


class MajlisOut(BaseModel):
    """Full detail."""
    id: UUID
    title: str
    description: Optional[str] = None
    location: Optional[str] = None
    starts_at: datetime            # aware UTC
    duration_minutes: int
    status: MajlisStatus
    skip_reminder: bool
    creator_id: UUID
    creator_name: Optional[str] = None
    created_at: datetime
    cancelled_at: Optional[datetime] = None
    participants: List[MajlisParticipantOut] = Field(default_factory=list)
    files: List[MajlisFileOut] = Field(default_factory=list)
    #: True when the caller may edit/cancel this row (creator or majlis:manage).
    can_manage: bool = False


class MajlisPageOut(BaseModel):
    """One page of the `Mening majlislarim` / `Tarix` lists."""
    total: int
    page: int
    page_size: int
    items: List[MajlisListItemOut] = Field(default_factory=list)


class MajlisDayCountOut(BaseModel):
    """One cell of the month grid.

    Ikkita son alohida: kutilayotgan majlis qizil, tugagani yashil ko'rsatiladi.
    Bitta yig'ma son bo'lsa rangni tanlab bo'lmasdi.
    """
    day: str        # YYYY-MM-DD, Asia/Tashkent
    #: Hali bo'lmagan, bekor qilinmagan majlislar — qizil belgi.
    count: int
    #: Tugagan yoki bekor qilinganlari — yashil belgi.
    closed_count: int = 0


class MajlisTodayCountOut(BaseModel):
    count: int
