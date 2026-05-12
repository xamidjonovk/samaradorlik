"""Districts domain — Pydantic v2 schemas."""
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class DistrictOut(BaseModel):
    id: UUID
    name_uz: str
    name_ru: str
    name_en: str
    sort_order: int
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}
