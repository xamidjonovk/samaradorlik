from datetime import datetime
from typing import Any, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ChartOut(BaseModel):
    """A ready-to-render chart: the series are already aggregated server-side."""
    type: str
    title: str
    x_key: str
    x_label: str
    series: List[str]
    aggregate: str
    data: List[dict[str, Any]]


class ColumnOut(BaseModel):
    name: str
    type: str


class DataReportVersionOut(BaseModel):
    id: UUID
    version_no: int
    filename: str
    size_bytes: int
    sheet_name: Optional[str] = None
    columns: List[ColumnOut] = []
    row_count: int
    charts: List[ChartOut] = []
    insights: List[str] = []
    summary: Optional[str] = None
    ai_error: Optional[str] = None
    uploaded_by: UUID
    created_at: datetime

    model_config = {"from_attributes": True}


class DataReportOut(BaseModel):
    id: UUID
    title: str
    prompt: Optional[str] = None
    owner_id: UUID
    owner_name: Optional[str] = None
    department_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime
    version_count: int = 0
    # Newest version, fully expanded — the dashboard renders straight from this.
    latest: Optional[DataReportVersionOut] = None
    # Ascending version_no + created_at only; enough for a history picker
    # without shipping every chart payload.
    history: List["DataReportVersionRef"] = []
    can_edit: bool = False

    model_config = {"from_attributes": True}


class DataReportVersionRef(BaseModel):
    id: UUID
    version_no: int
    filename: str
    row_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


class DataReportUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    prompt: Optional[str] = None
