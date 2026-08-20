from __future__ import annotations
from datetime import datetime
from typing import Any, Literal
from uuid import UUID
from pydantic import BaseModel, Field

class EvidenceIn(BaseModel):
    kind: Literal['task','file','message','problem','external']
    ref_type: str = Field(min_length=1, max_length=64)
    ref_id: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=500)
    excerpt: str | None = Field(None, max_length=10000)
    source_url: str | None = Field(None, max_length=1024)
    checksum: str | None = Field(None, max_length=128)
    metadata: dict[str, Any] = Field(default_factory=dict)
    snapshot_locator: dict[str, Any] = Field(default_factory=dict)
    source_updated_at: datetime | None = None

class CaseCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    question: str = Field(min_length=3, max_length=10000)
    sensitivity: Literal['internal','restricted','confidential'] = 'internal'
    evidence: list[EvidenceIn] = Field(default_factory=list, max_length=100)
class CaseUpdate(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=300)
    question: str | None = Field(None, min_length=3, max_length=10000)
    sensitivity: Literal['internal','restricted','confidential'] | None = None

class CouncilRunIn(BaseModel):
    agent_keys: list[str] = Field(default_factory=lambda: ['operations','finance','legal','critic','strategist'], max_length=8)
    provider_enabled: bool = False

class CouncilGraphRunIn(BaseModel):
    question: str | None = Field(None, min_length=3, max_length=10000)
    agent_keys: list[str] = Field(default_factory=lambda: ['operations','finance','legal','critic','strategist'], max_length=6)

class CouncilGraphRunOut(BaseModel):
    run_id: UUID
    status: str

class CouncilMessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=10000)
    reply_to_id: str | None = Field(None, max_length=160)
    reply_to_agent: str | None = Field(None, max_length=64)
    evidence_ids: list[UUID] = Field(default_factory=list, max_length=20)
    use_current_data: bool = True
    agent_keys: list[str] = Field(default_factory=lambda: ['operations','finance','legal','critic','strategist'], max_length=8)
    provider_enabled: bool = True

class CouncilForwardIn(BaseModel):
    recipient_id: UUID
    text: str = Field(min_length=1, max_length=10000)
    reply_to_id: str | None = Field(None, max_length=160)
    idempotency_key: str = Field(min_length=8, max_length=128)

class CouncilEmployeeReplyIn(BaseModel):
    text: str = Field(min_length=1, max_length=10000)

class ActionProposalIn(BaseModel):
    action_type: Literal['create_task','send_message','schedule_meeting','request_information','escalate_case']
    payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str = Field(min_length=8, max_length=128)

class ConfirmActionIn(BaseModel):
    confirmation_text: Literal['CONFIRM']
    expected_payload_hash: str = Field(min_length=64, max_length=64)
    expected_version: int = Field(ge=1)

class ActionEditIn(BaseModel):
    payload: dict[str, Any]
    reason: str = Field(min_length=3, max_length=1000)

class ActionRejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)

class ClaimChallengeIn(BaseModel):
    reason: str = Field(min_length=3, max_length=2000)
    evidence_ids: list[UUID] = Field(default_factory=list, max_length=20)

class MissionCreate(BaseModel):
    objective: str = Field(min_length=3, max_length=2000)
    metric_key: str = Field(min_length=1, max_length=128)
    baseline: float
    target: float

class SnapshotIn(BaseModel):
    value: float
    note: str | None = Field(None, max_length=2000)

class ScenarioOptionIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    expected_delta: float = 0
    confidence: int = Field(ge=0, le=100)
    assumptions: list[str] = Field(default_factory=list, max_length=20)

class ScenarioCompareIn(BaseModel):
    baseline: float
    options: list[ScenarioOptionIn] = Field(min_length=1, max_length=10)
    workload: dict[str, float] = Field(default_factory=dict)
    dependencies: list[dict[str, Any]] = Field(default_factory=list, max_length=100)

class HandoffIn(BaseModel):
    problem_id: UUID
    title: str = Field(min_length=3, max_length=300)
    question: str = Field(min_length=3, max_length=10000)
    evidence: list[EvidenceIn] = Field(default_factory=list, max_length=100)

class IdOut(BaseModel):
    id: UUID

class CaseOut(BaseModel):
    id: UUID; owner_id: UUID; title: str; question: str; status: str; sensitivity: str; evidence_version: int; summary: str | None; confidence: int; created_at: datetime
    model_config = {'from_attributes': True}

class ActionOut(BaseModel):
    id: UUID; case_id: UUID; action_type: str; payload: dict[str, Any]; payload_hash: str; version: int; dry_run: dict[str, Any]; risk_level: str; status: str; idempotency_key: str; receipt: dict[str, Any] | None; expires_at: datetime | None
    model_config = {'from_attributes': True}
