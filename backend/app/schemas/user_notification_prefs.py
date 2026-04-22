from pydantic import BaseModel, Field, field_validator


class UserNotificationPrefsOut(BaseModel):
    quiet_start: int | None = None
    quiet_end: int | None = None
    muted_events: list[str] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class UserNotificationPrefsUpdate(BaseModel):
    quiet_start: int | None = None
    quiet_end: int | None = None
    muted_events: list[str] = Field(default_factory=list)

    @field_validator("quiet_start", "quiet_end")
    @classmethod
    def _hour_range(cls, v: int | None) -> int | None:
        if v is None:
            return v
        if not 0 <= v <= 23:
            raise ValueError("hour must be 0..23")
        return v

    @field_validator("muted_events")
    @classmethod
    def _dedupe_and_trim(cls, v: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for ev in v:
            ev = (ev or "").strip()
            if not ev or ev in seen:
                continue
            if len(ev) > 64:
                raise ValueError("event_type too long")
            seen.add(ev)
            out.append(ev)
        return out
