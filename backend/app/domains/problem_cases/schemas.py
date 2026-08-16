from __future__ import annotations
from datetime import datetime
from typing import Literal
from uuid import UUID
from pydantic import AliasChoices, BaseModel, Field, model_validator
from .models import Confidentiality, ProblemSeverity, ProblemSource, ProblemStatus, RequestStatus

class CaseCreate(BaseModel):
    title: str = Field(min_length=3, max_length=300); initial_description: str = Field(min_length=10, max_length=20000, validation_alias=AliasChoices("initial_description", "description"))
    impact_description: str | None = Field(None, max_length=10000, validation_alias=AliasChoices("impact_description", "impact")); source_type: ProblemSource = ProblemSource.STANDALONE
    linked_task_id: UUID | None = None; linked_response_id: UUID | None = None; occurred_at: datetime | None = None
    department_id: UUID | None = None; territory_id: UUID | None = None; severity: ProblemSeverity = ProblemSeverity.MEDIUM
    confidentiality: Confidentiality = Confidentiality.NORMAL; selected_leader_id: UUID | None = None
    @model_validator(mode="after")
    def task_source_needs_link(self):
        if self.source_type == ProblemSource.TASK_RESPONSE and not self.linked_task_id: raise ValueError("linked_task_id is required for task_response")
        return self
class CaseUpdate(BaseModel):
    title: str | None = Field(None, min_length=3, max_length=300)
    initial_description: str | None = Field(None, min_length=10, max_length=20000)
    impact_description: str | None = Field(None, max_length=10000)
    severity: ProblemSeverity | None = None
    confidentiality: Confidentiality | None = None
    expected_version: int
class StartAnalysis(BaseModel): consent: bool; expected_version: int
class WhyAnswerCreate(BaseModel): text: str = Field(min_length=1, max_length=20000); expected_version: int
class InformationRequestCreate(BaseModel): recipient_id: UUID; question_text: str = Field(min_length=5, max_length=4000); selection_basis: str = Field(min_length=3, max_length=1000); expected_version: int; due_at: datetime | None = None; why_step_id: UUID | None = None
class RequestAnswerCreate(BaseModel): text: str | None = Field(None, max_length=20000); suggested_recipient_id: UUID | None = None; expected_version: int
class RequestDecline(BaseModel): reason: str = Field(min_length=3, max_length=2000); suggested_recipient_id: UUID | None = None; expected_version: int
class RequestExtension(BaseModel): requested_due_at: datetime; reason: str = Field(min_length=3, max_length=2000); expected_version: int
class RerouteRequest(BaseModel): request_id: UUID; recipient_id: UUID; selection_basis: str = Field(min_length=3, max_length=1000); expected_version: int
class ReporterReview(BaseModel): decision: Literal["confirm", "correct", "add_evidence"]; note: str | None = Field(None, max_length=10000); expected_version: int
class SubmitToLeader(BaseModel): leader_id: UUID | None = None; expected_version: int; idempotency_key: UUID
class MessageCreate(BaseModel): body: str = Field(min_length=1, max_length=20000); reply_to_id: UUID | None = None; idempotency_key: UUID
class ResolveCase(BaseModel): resolution_note: str = Field(min_length=5, max_length=10000); expected_version: int
class EscalateCase(BaseModel): leader_id: UUID | None = None; summary: str = Field(min_length=5, max_length=20000); expected_version: int; idempotency_key: UUID
class ReopenRequest(BaseModel): reason: str = Field(min_length=5, max_length=10000); expected_version: int
class CouncilRoute(BaseModel): question: str = Field(min_length=5, max_length=5000); expected_version: int
class FileMetadataCreate(BaseModel):
    """Binary is uploaded through the platform's presigned-file flow; this binds it to a case."""
    object_key: str = Field(min_length=3, max_length=512); filename: str = Field(min_length=1, max_length=512)
    content_type: str = Field(min_length=3, max_length=160); size_bytes: int = Field(gt=0, le=200_000_000); checksum: str = Field(min_length=16, max_length=128)
    request_id: UUID | None = None; message_id: UUID | None = None; expected_version: int

class UserRef(BaseModel): id: UUID; full_name: str; job_title: str | None = None; department_id: UUID | None = None; avatar_key: str | None = None; avatar_url: str | None = None
class WhyStepOut(BaseModel): id: UUID; level: int; question_text: str; question_goal: str; asked_to: UUID | None; answer_summary: str | None; status: str; is_canonical: bool; created_at: datetime; answered_at: datetime | None
class RequestOut(BaseModel):
    id: UUID; recipient_id: UUID; question_text: str; selection_basis: str; status: RequestStatus
    due_at: datetime; reminder_count: int; created_at: datetime; answered_at: datetime | None
    problem_version: int | None = None
class RouteOut(BaseModel): id: UUID; sequence_no: int; from_user_id: UUID | None; to_leader_id: UUID; route_type: str; selection_mode: str; selection_reason: str; status: str; sent_at: datetime
class MessageOut(BaseModel): id: UUID; author_id: UUID; body: str; message_type: str; created_at: datetime; read_at: datetime | None
class FileOut(BaseModel): id: UUID; filename: str; content_type: str; size_bytes: int; checksum: str; uploader_id: UUID; created_at: datetime; url: str
class TimelineEventOut(BaseModel): id: UUID; event_type: str; actor_id: UUID | None; payload: dict; occurred_at: datetime
class CaseOut(BaseModel):
    id: UUID; reporter_id: UUID; source_type: ProblemSource; title: str; initial_description: str; impact_description: str | None
    linked_task_id: UUID | None; linked_response_id: UUID | None; severity: ProblemSeverity; confidentiality: Confidentiality; status: ProblemStatus
    root_cause_kind: str | None; root_cause_summary: str | None; root_cause_status: str | None; confidence: int | None
    selected_leader_id: UUID | None; current_leader_id: UUID | None; current_route_level: int; council_case_id: UUID | None; version: int; created_at: datetime; last_activity_at: datetime; published_at: datetime | None; resolved_at: datetime | None
class CaseDetailOut(CaseOut):
    reporter: UserRef | None = None; current_leader: UserRef | None = None; executive_summary: str | None = None
    why_steps: list[WhyStepOut] = Field(default_factory=list); files: list[FileOut] = Field(default_factory=list)
    pending_requests: list[RequestOut] = Field(default_factory=list); routes: list[RouteOut] = Field(default_factory=list)
    messages: list[MessageOut] = Field(default_factory=list); timeline: list[TimelineEventOut] = Field(default_factory=list)
class EligibleLeaderOut(BaseModel): default_leader: UserRef | None; eligible: list[UserRef]; reason: str | None
class CouncilRouteOut(BaseModel): problem_id: UUID; council_case_id: UUID | None; status: ProblemStatus; question: str; contract: str
class InformationRequestSuggestionOut(BaseModel): recipient: UserRef; selection_basis: str; proposed_question: str; rank: int; requires_reporter_confirmation: Literal[True] = True
