from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.db.session import Base


class ProblemSource(str, enum.Enum): STANDALONE = "standalone"; TASK_RESPONSE = "task_response"
class ProblemSeverity(str, enum.Enum): LOW = "low"; MEDIUM = "medium"; HIGH = "high"; CRITICAL = "critical"
class Confidentiality(str, enum.Enum): NORMAL = "normal"; RESTRICTED = "restricted"
class ProblemStatus(str, enum.Enum):
    DRAFT="draft"; INTAKE="intake"; INTERVIEWING_REPORTER="interviewing_reporter"; COLLECTING_RESPONSES="collecting_responses"; ANALYZING="analyzing"; NEEDS_MORE_INFO="needs_more_info"; ROOT_CAUSE_READY="root_cause_ready"; REPORTER_REVIEW="reporter_review"; READY_TO_SEND="ready_to_send"; READY_TO_SEND_WITH_PENDING="ready_to_send_with_pending"; INCOMPLETE_ESCALATED="incomplete_escalated"; SENT_TO_LEADER="sent_to_leader"; LEADER_REVIEWING="leader_reviewing"; ESCALATED_TO_NEXT_LEADER="escalated_to_next_leader"; COUNCIL_CASE_CREATED="council_case_created"; ACTIONED="actioned"; RESOLVED="resolved"; CLOSED="closed"; CRITICAL_EARLY_ALERT="critical_early_alert"; PAUSED_BY_REPORTER="paused_by_reporter"; AWAITING_RECIPIENT_SELECTION="awaiting_recipient_selection"; AWAITING_LEADER_SELECTION="awaiting_leader_selection"; CANCELLED="cancelled"; RESTRICTED_REVIEW="restricted_review"
class WhyStatus(str, enum.Enum): PLANNED="planned"; ASKED="asked"; ANSWERED="answered"; SUPERSEDED="superseded"; SKIPPED="skipped"
class RequestStatus(str, enum.Enum): PENDING="pending"; DELIVERED="delivered"; ANSWERED="answered"; DECLINED="declined"; OVERDUE="overdue"; CANCELLED="cancelled"
class RouteType(str, enum.Enum): REPORTER_SUBMIT="reporter_submit"; LEADER_ESCALATION="leader_escalation"; CRITICAL_AUTO="critical_auto"; RESTRICTED="restricted"
class RouteStatus(str, enum.Enum): SENT="sent"; SEEN="seen"; REVIEWING="reviewing"; RESOLVED="resolved"; SUPERSEDED="superseded"
class ParticipantRole(str, enum.Enum): REPORTER="reporter"; CURRENT_LEADER="current_leader"; PREVIOUS_LEADER="previous_leader"; RESPONDENT="respondent"; MENTIONED="mentioned"; TRIAGER="triager"


class ProblemCase(Base):
    __tablename__ = "problem_cases"
    __table_args__ = (
        Index("ux_problem_case_linked_response", "linked_response_id", unique=True, postgresql_where=text("linked_response_id IS NOT NULL")),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reporter_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True)
    source_type: Mapped[ProblemSource] = mapped_column(SAEnum(ProblemSource), nullable=False, default=ProblemSource.STANDALONE)
    linked_task_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="SET NULL"), index=True)
    linked_response_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("task_responses.id", ondelete="SET NULL"), index=True)
    linked_blocker_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("blockers.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    initial_description: Mapped[str] = mapped_column(Text, nullable=False)
    impact_description: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    territory_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("departments.id", ondelete="SET NULL"), index=True)
    severity: Mapped[ProblemSeverity] = mapped_column(SAEnum(ProblemSeverity), default=ProblemSeverity.MEDIUM, nullable=False)
    confidentiality: Mapped[Confidentiality] = mapped_column(SAEnum(Confidentiality), default=Confidentiality.NORMAL, nullable=False)
    status: Mapped[ProblemStatus] = mapped_column(SAEnum(ProblemStatus), default=ProblemStatus.DRAFT, nullable=False, index=True)
    root_cause_kind: Mapped[str | None] = mapped_column(String(64))
    root_cause_summary: Mapped[str | None] = mapped_column(Text)
    root_cause_status: Mapped[str | None] = mapped_column(String(32))
    confidence: Mapped[int | None] = mapped_column(Integer)
    confidence_factors: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    selected_leader_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True)
    current_leader_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True)
    routing_reason: Mapped[str | None] = mapped_column(Text)
    current_route_level: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    council_case_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ai_decision_cases.id", ondelete="SET NULL"),
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True)); resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True)); closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProblemWhyStep(Base):
    __tablename__="problem_why_steps"; __table_args__=(
        Index("ix_problem_why_case_level", "problem_id", "level"),
        Index("ux_problem_why_canonical_level", "problem_id", "level", unique=True, postgresql_where=text("is_canonical IS TRUE")),
    )
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4); problem_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_cases.id", ondelete="CASCADE"), index=True)
    level: Mapped[int] = mapped_column(Integer, nullable=False); question_text: Mapped[str] = mapped_column(Text, nullable=False); question_goal: Mapped[str] = mapped_column(String(255), nullable=False)
    asked_to: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id")); based_on_evidence_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False); answer_summary: Mapped[str | None] = mapped_column(Text)
    status: Mapped[WhyStatus] = mapped_column(SAEnum(WhyStatus), default=WhyStatus.PLANNED, nullable=False); is_canonical: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False); model_version: Mapped[str | None] = mapped_column(String(80)); prompt_hash: Mapped[str | None] = mapped_column(String(128)); created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow); answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProblemInformationRequest(Base):
    __tablename__="problem_information_requests"; __table_args__=(UniqueConstraint("idempotency_key", name="uq_problem_request_idempotency"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4); problem_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_cases.id", ondelete="CASCADE"), index=True); why_step_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_why_steps.id", ondelete="SET NULL")); recipient_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True)
    selection_basis: Mapped[str] = mapped_column(Text, nullable=False); selection_evidence_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False); question_text: Mapped[str] = mapped_column(Text, nullable=False); status: Mapped[RequestStatus] = mapped_column(SAEnum(RequestStatus), default=RequestStatus.PENDING, nullable=False); due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False); reminder_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False); delivery_channels: Mapped[list] = mapped_column(JSONB, default=list, nullable=False); delivery_outcomes: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False); created_by_type: Mapped[str] = mapped_column(String(16), default="ai", nullable=False); idempotency_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, nullable=False); created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow); answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProblemAnswer(Base):
    __tablename__="problem_answers"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4); request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_information_requests.id", ondelete="CASCADE"), index=True); author_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id")); text: Mapped[str | None] = mapped_column(Text); decline_reason: Mapped[str | None] = mapped_column(Text); suggested_recipient_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id")); version: Mapped[int] = mapped_column(Integer, default=1); is_current: Mapped[bool] = mapped_column(Boolean, default=True); created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow); edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProblemRoute(Base):
    __tablename__="problem_routes"; __table_args__=(UniqueConstraint("problem_id", "sequence_no", name="uq_problem_route_sequence"), UniqueConstraint("idempotency_key", name="uq_problem_route_idempotency"))
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4); problem_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_cases.id", ondelete="CASCADE"), index=True); sequence_no: Mapped[int] = mapped_column(Integer, nullable=False); from_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id")); to_leader_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True); route_type: Mapped[RouteType] = mapped_column(SAEnum(RouteType), nullable=False); selection_mode: Mapped[str] = mapped_column(String(32), nullable=False); selection_reason: Mapped[str] = mapped_column(Text, nullable=False); summary_snapshot_hash: Mapped[str] = mapped_column(String(128), nullable=False); problem_version: Mapped[int] = mapped_column(Integer, nullable=False); status: Mapped[RouteStatus] = mapped_column(SAEnum(RouteStatus), default=RouteStatus.SENT, nullable=False); idempotency_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, nullable=False); sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow); seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True)); closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProblemMessage(Base):
    __tablename__="problem_messages"; __table_args__=(UniqueConstraint("idempotency_key", name="uq_problem_message_idempotency"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4); problem_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_cases.id", ondelete="CASCADE"), index=True); route_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_routes.id", ondelete="SET NULL")); author_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id")); message_type: Mapped[str] = mapped_column(String(16), default="text", nullable=False); body: Mapped[str] = mapped_column(Text, nullable=False); version: Mapped[int] = mapped_column(Integer, default=1); is_current: Mapped[bool] = mapped_column(Boolean, default=True); reply_to_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_messages.id")); read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True)); idempotency_key: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, nullable=False); created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow); edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProblemEvent(Base):
    __tablename__="problem_events"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4); problem_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_cases.id", ondelete="CASCADE"), index=True); actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id")); event_type: Mapped[str] = mapped_column(String(96), nullable=False); payload: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False); correlation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, nullable=False); occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)


class ProblemParticipant(Base):
    __tablename__ = "problem_participants"
    __table_args__ = (UniqueConstraint("problem_id", "user_id", "role", name="uq_problem_participant_role"),)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    problem_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_cases.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True)
    role: Mapped[ParticipantRole] = mapped_column(SAEnum(ParticipantRole), nullable=False)
    access_level: Mapped[str] = mapped_column(String(24), default="full", nullable=False)
    added_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"))
    route_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_routes.id", ondelete="SET NULL"))
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProblemFile(Base):
    """Metadata only. Binary storage is deliberately delegated to MinIO adapter."""
    __tablename__ = "problem_files"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    problem_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_cases.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_messages.id", ondelete="SET NULL"))
    request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_information_requests.id", ondelete="SET NULL"))
    object_key: Mapped[str] = mapped_column(String(512), nullable=False); filename: Mapped[str] = mapped_column(String(512), nullable=False)
    content_type: Mapped[str] = mapped_column(String(160), nullable=False); size_bytes: Mapped[int] = mapped_column(Integer, nullable=False); checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    uploader_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id")); created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class ProblemSummaryVersion(Base):
    __tablename__ = "problem_summary_versions"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    problem_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("problem_cases.id", ondelete="CASCADE"), index=True)
    based_on_event_cursor: Mapped[str | None] = mapped_column(String(100)); summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    supported_claim_ids: Mapped[list] = mapped_column(JSONB, default=list, nullable=False); pending_items: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    created_by_type: Mapped[str] = mapped_column(String(16), nullable=False); created_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id")); summary_hash: Mapped[str] = mapped_column(String(128), nullable=False); model_version: Mapped[str | None] = mapped_column(String(80)); prompt_hash: Mapped[str | None] = mapped_column(String(128)); created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
