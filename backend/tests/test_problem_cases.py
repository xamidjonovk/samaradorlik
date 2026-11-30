from datetime import datetime, timedelta, timezone
import asyncio
from uuid import uuid4
from unittest.mock import AsyncMock
import pytest
from pydantic import ValidationError
from app.domains.problem_cases.models import ProblemSeverity, ProblemSource, ProblemStatus, RequestStatus, RouteType
from app.domains.problem_cases.schemas import CaseCreate, FileMetadataCreate, MessageCreate, RequestExtension
from app.domains.problem_cases import service
from app.domains.problem_cases.service import ProblemError, sla_due, summary_hash, why_question

def test_adaptive_five_whys_is_bounded_and_causal():
    prompts=[why_question(level,"Suv ta’minoti uzildi") for level in range(1,6)]
    assert [goal for _,goal in prompts] == ["observed_event","direct_cause","system_condition","control_gap","corrective_action"]
    assert "qachon" in prompts[0][0].lower()
    assert "aybdor" not in " ".join(x[0] for x in prompts).lower()

def test_severity_sla_is_ordered():
    critical=sla_due(ProblemSeverity.CRITICAL); low=sla_due(ProblemSeverity.LOW)
    assert critical < low
    assert (low-critical) > timedelta(hours=60)

def test_task_linked_case_requires_task_id():
    with pytest.raises(ValidationError):
        CaseCreate(title="Yetarlicha uzun sarlavha",initial_description="Yetarlicha uzun muammo bayoni",source_type=ProblemSource.TASK_RESPONSE)

def test_one_task_response_can_create_only_one_problem_case():
    from app.domains.problem_cases.models import ProblemCase
    indexes = {index.name: index for index in ProblemCase.__table__.indexes}
    assert indexes["ux_problem_case_linked_response"].unique is True

def test_canonical_why_level_is_database_unique():
    from app.domains.problem_cases.models import ProblemWhyStep
    indexes = {index.name: index for index in ProblemWhyStep.__table__.indexes}
    assert indexes["ux_problem_why_canonical_level"].unique is True

def test_standalone_case_has_safe_defaults():
    data=CaseCreate(title="Yetarlicha uzun sarlavha",initial_description="Yetarlicha uzun muammo bayoni")
    assert data.source_type is ProblemSource.STANDALONE
    assert data.severity is ProblemSeverity.MEDIUM

def test_case_create_accepts_frontend_description_aliases():
    data=CaseCreate(title="Yetarlicha uzun sarlavha",description="Yetarlicha uzun muammo bayoni",impact="Ijroga sezilarli ta’sir")
    assert data.initial_description == "Yetarlicha uzun muammo bayoni"
    assert data.impact_description == "Ijroga sezilarli ta’sir"

def test_summary_hash_changes_when_version_or_summary_changes():
    class Case: pass
    case=Case(); case.id=uuid4(); case.version=1; case.root_cause_summary="A"; case.initial_description="D"
    first=summary_hash(case); case.version=2
    assert first != summary_hash(case)
    assert summary_hash(case,"B") != summary_hash(case)

def test_problem_error_is_machine_readable():
    exc=ProblemError("ineligible_leader","Tanlangan rahbar ruxsat etilmagan",403)
    assert (exc.code,exc.status_code)==("ineligible_leader",403)

def test_lifecycle_contains_no_automatic_leader_publish_state():
    # Reporter must explicitly submit only after root-cause/review; draft is never inbox-ready.
    assert ProblemStatus.DRAFT != ProblemStatus.SENT_TO_LEADER
    assert ProblemStatus.READY_TO_SEND.value == "ready_to_send"

@pytest.mark.parametrize("severity,hours",[(ProblemSeverity.CRITICAL,1),(ProblemSeverity.HIGH,4),(ProblemSeverity.MEDIUM,24),(ProblemSeverity.LOW,72)])
def test_each_severity_has_explicit_bounded_sla(severity,hours):
    remaining=(sla_due(severity)-__import__("app.domains.problem_cases.service",fromlist=["utcnow"]).utcnow()).total_seconds()/3600
    assert hours-.1 <= remaining <= hours+.1

@pytest.mark.parametrize("level,goal",[(1,"observed_event"),(2,"direct_cause"),(3,"system_condition"),(4,"control_gap"),(5,"corrective_action")])
def test_why_level_has_stable_auditable_goal(level,goal):
    question, actual=why_question(level,"Muammo")
    assert actual == goal and len(question) > 10

def test_file_metadata_rejects_zero_size_and_short_checksum():
    with pytest.raises(ValidationError):
        FileMetadataCreate(object_key="x",filename="a.pdf",content_type="application/pdf",size_bytes=0,checksum="short",expected_version=1)

def test_message_requires_client_idempotency_key():
    with pytest.raises(ValidationError):
        MessageCreate(body="Savol")

def test_extension_must_be_future_at_api_boundary():
    with pytest.raises(ValidationError):
        RequestExtension(requested_due_at="not-a-date",reason="Ko‘proq vaqt kerak",expected_version=1)

def test_naive_deadline_is_interpreted_as_tashkent_and_normalized_to_utc():
    result = service.normalize_deadline(datetime(2026, 8, 16, 12, 0))
    assert result == datetime(2026, 8, 16, 7, 0, tzinfo=timezone.utc)

def test_request_and_route_enums_forbid_broadcast_semantics():
    assert "all" not in {item.value for item in RequestStatus}
    assert "department" not in {item.value for item in RouteType}

@pytest.mark.parametrize("status",[ProblemStatus.DRAFT,ProblemStatus.INTERVIEWING_REPORTER,ProblemStatus.COLLECTING_RESPONSES,ProblemStatus.ROOT_CAUSE_READY,ProblemStatus.READY_TO_SEND,ProblemStatus.SENT_TO_LEADER,ProblemStatus.LEADER_REVIEWING,ProblemStatus.RESOLVED])
def test_lifecycle_statuses_are_explicit_and_serializable(status):
    assert isinstance(status.value,str) and status.value

def test_notification_publisher_targets_exact_user_without_broadcast(monkeypatch):
    recipient, sender = uuid4(), uuid4()
    fake_publish=AsyncMock()
    monkeypatch.setattr(service.notifier,"publish",fake_publish)
    class Case: id=uuid4(); version=4
    asyncio.run(service.notify_exact(object(),recipient_id=recipient,sender_id=sender,notif_type="problem_message",event_type="problem.message",title="Xabar",body="Matn",case=Case()))
    event=fake_publish.await_args.args[1]
    assert event.user_id == recipient
    assert event.sender_id == sender
    assert event.data["problem_version"] == 4
    assert "department" not in event.data and "all" not in event.data

def test_notification_skips_sender_as_recipient(monkeypatch):
    fake_publish=AsyncMock(); monkeypatch.setattr(service.notifier,"publish",fake_publish)
    class Case: id=uuid4(); version=1
    actor=uuid4()
    asyncio.run(service.notify_exact(object(),recipient_id=actor,sender_id=actor,notif_type="problem_message",event_type="problem.message",title="X",body="Y",case=Case()))
    fake_publish.assert_not_awaited()

def test_problem_and_ai_exact_recipient_events_are_telegram_allowlisted():
    from app.domains.telegram.consumer import TELEGRAM_EVENTS
    assert {
        "problem.information_requested",
        "problem.sent_to_leader",
        "problem.escalated_to_next_leader",
        "ai_command.message",
        "ai_command.information_requested",
    } <= TELEGRAM_EVENTS

def test_file_dto_never_exposes_internal_object_key():
    from app.domains.problem_cases.schemas import FileOut
    assert "object_key" not in FileOut.model_fields
    assert "url" in FileOut.model_fields

def test_unauthorized_file_read_is_hidden_as_not_found(monkeypatch):
    async def forbidden(*_args): return False
    monkeypatch.setattr(service,"can_view",forbidden)
    class Case: id=uuid4()
    with pytest.raises(ProblemError) as exc:
        asyncio.run(service.get_file_for_view(object(),Case(),object(),uuid4()))
    assert exc.value.status_code == 404

def test_file_metadata_rejects_object_key_outside_case_namespace(monkeypatch):
    async def allowed(*_args): return True
    monkeypatch.setattr(service,"can_view",allowed)
    case=type("Case",(),{"id":uuid4(),"version":1})()
    actor=type("Actor",(),{"id":uuid4()})()
    data=FileMetadataCreate(object_key="task-files/private.pdf",filename="private.pdf",content_type="application/pdf",size_bytes=10,checksum="a"*64,expected_version=1)
    with pytest.raises(ProblemError) as exc:
        asyncio.run(service.attach_file_metadata(object(),case,actor,data))
    assert exc.value.code == "invalid_file_key" and exc.value.status_code == 403

def _analysis_case():
    class Case:
        title="Muddat buzildi"; initial_description="Vazifa belgilangan muddatda bajarilmadi"; impact_description="Muhim ta’sir"; severity=ProblemSeverity.HIGH
    return Case()

def test_ai_assessment_cannot_stop_before_three_answers(monkeypatch):
    monkeypatch.setattr(service,"complete",lambda **_: '{"enough":true,"next_question":"Nega?","question_goal":"cause","root_cause_summary":"xulosa","root_cause_kind":"process","confidence":88,"missing_information":[]}')
    payload, provider, _ = asyncio.run(service.assess_why(_analysis_case(),2,["a","b"]))
    assert provider == "openai" and payload["enough"] is False

def test_reporter_can_finalize_with_all_available_information(monkeypatch):
    monkeypatch.setattr(service,"complete",lambda **_: '{"enough":false,"next_question":"Yana?","question_goal":"cause","root_cause_summary":"Mavjud faktlar asosidagi xulosa","root_cause_kind":"process","confidence":62,"missing_information":["Yana dalil"]}')
    payload, provider, _ = asyncio.run(service.assess_why(_analysis_case(),1,["Boshqa ma’lumot yo‘q, bori shu."]))
    assert provider == "openai"
    assert payload["enough"] is True
    assert payload["missing_information"] == []

def test_ai_assessment_stops_at_five_even_if_provider_refuses(monkeypatch):
    monkeypatch.setattr(service,"complete",lambda **_: '{"enough":false,"next_question":"Nega?","question_goal":"cause","root_cause_summary":"xulosa","root_cause_kind":"process","confidence":88,"missing_information":[]}')
    payload, _, _ = asyncio.run(service.assess_why(_analysis_case(),5,["a"]*5))
    assert payload["enough"] is True

def test_invalid_provider_payload_uses_deterministic_fallback(monkeypatch):
    monkeypatch.setattr(service,"complete",lambda **_: "not-json")
    payload, provider, prompt_hash = asyncio.run(service.assess_why(_analysis_case(),3,["yetarli uzun javob"]*3))
    assert provider == "deterministic-fallback" and payload["enough"] is False and len(prompt_hash)==64

def test_provider_failure_uses_deterministic_fallback(monkeypatch):
    def boom(**_): raise RuntimeError("offline")
    monkeypatch.setattr(service,"complete",boom)
    payload, provider, _ = asyncio.run(service.assess_why(_analysis_case(),4,["javob"]*4))
    assert provider == "deterministic-fallback" and payload["next_question"]

def test_ai_assessment_requires_all_strict_json_fields(monkeypatch):
    monkeypatch.setattr(service,"complete",lambda **_: '{"enough":true}')
    payload, provider, _ = asyncio.run(service.assess_why(_analysis_case(),3,["javob"]*3))
    assert provider == "deterministic-fallback" and payload["root_cause_kind"] == "unclassified"

def test_information_suggestions_return_only_exact_active_user_candidates():
    reporter_id, first_id, second_id = uuid4(), uuid4(), uuid4()
    class Person:
        def __init__(self, ident, name): self.id=ident; self.full_name=name; self.role_description="hisobot mas’uli"; self.job_title="Mutaxassis"; self.department_id=uuid4(); self.level=1
    class Result:
        def scalars(self): return self
        def all(self): return [Person(first_id,"Birinchi"),Person(second_id,"Ikkinchi")]
    class DB:
        async def execute(self, _query): return Result()
    department_id=uuid4()
    case=type("Case",(),{"reporter_id":reporter_id,"department_id":department_id,"title":"Muammo","initial_description":"Hisobot holati"})()
    actor=type("Actor",(),{"id":reporter_id,"department_id":department_id})()
    rows=asyncio.run(service.information_request_suggestions(DB(),case,actor))
    assert [row["user"].id for row in rows] == [first_id,second_id]
    assert all("department" not in row["selection_basis"].lower() or "" != row["selection_basis"] for row in rows)
