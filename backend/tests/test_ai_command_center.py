from types import SimpleNamespace
from uuid import uuid4

import pytest
import app.shared.db.registry  # noqa: F401 — configure all ORM relationships

from app.domains.ai_command_center.service import (
    CASE_TRANSITIONS, allows_external_council, can_access_case, can_forward_case_to, confidence, council_chat_sort_key, dry_run, evidence_fingerprint,
    graph_projection, payload_hash, require_case_transition, scenario_compare,
    trusted_finding_sources,
)
from app.domains.ai_command_center import service


def test_confidence_starts_conservative_without_evidence():
    assert confidence(evidence_count=0) == 20


def test_confidence_is_bounded_at_one_hundred():
    assert confidence(evidence_count=100, direct_count=100) == 100


def test_confidence_is_penalized_by_contestation():
    assert confidence(evidence_count=1, contested_count=10) == 0


def test_payload_hash_is_order_independent():
    assert payload_hash({"a": 1, "b": 2}) == payload_hash({"b": 2, "a": 1})


def test_payload_hash_changes_with_effective_payload():
    assert payload_hash({"recipient_id": "a"}) != payload_hash({"recipient_id": "b"})


def test_dry_run_rejects_missing_recipient():
    result = dry_run("send_message", {"text": "x"})
    assert not result["safe_to_confirm"]
    assert result["missing_fields"] == ["recipient_id"]


def test_dry_run_rejects_missing_task_assignee():
    assert dry_run("create_task", {"title": "x"})["missing_fields"] == ["assignee_id"]


def test_dry_run_is_safe_only_with_all_typed_fields():
    assert dry_run("send_message", {"recipient_id": "u", "text": "x"})["safe_to_confirm"]


def test_dry_run_carries_payload_hash_for_confirmation_integrity():
    result = dry_run("send_message", {"recipient_id": "u", "text": "x"})
    assert result["payload_hash"] == payload_hash({"recipient_id": "u", "text": "x"})


def test_evidence_fingerprint_is_order_independent():
    a = SimpleNamespace(kind="task", ref_type="task", ref_id="a", checksum=None)
    b = SimpleNamespace(kind="file", ref_type="file", ref_id="b", checksum="x")
    assert evidence_fingerprint([a, b]) == evidence_fingerprint([b, a])


def test_evidence_fingerprint_changes_when_source_snapshot_changes():
    a = SimpleNamespace(kind="task", ref_type="task", ref_id="a", checksum="v1")
    b = SimpleNamespace(kind="task", ref_type="task", ref_id="a", checksum="v2")
    assert evidence_fingerprint([a]) != evidence_fingerprint([b])


def test_graph_is_citation_first_not_free_text_only():
    case = SimpleNamespace(id=uuid4(), title="Case", evidence_version=2)
    evidence = SimpleNamespace(id=uuid4(), kind="task", label="Task 1", ref_id="t1", is_stale=False)
    claim = SimpleNamespace(id=uuid4(), statement="Supported claim", confidence=76, evidence_ids=[str(evidence.id)], claim_type="supported")
    graph = graph_projection(case, [evidence], [claim])
    assert any(edge["relation"] == "cites" for edge in graph["edges"])
    assert graph["version"] == 2


def test_graph_exposes_stale_evidence_state():
    case = SimpleNamespace(id=uuid4(), title="Case", evidence_version=1)
    evidence = SimpleNamespace(id=uuid4(), kind="file", label="Old", ref_id="f", is_stale=True)
    graph = graph_projection(case, [evidence], [])
    assert graph["nodes"][1]["is_stale"] is True


def test_scenario_compare_sorts_by_adjusted_confidence():
    rows = scenario_compare(baseline=20, options=[{"name": "weak", "expected_delta": 8, "confidence": 20}, {"name": "safe", "expected_delta": 4, "confidence": 90, "assumptions": ["staff"]}])
    assert [row["name"] for row in rows] == ["safe", "weak"]
    assert rows[0]["projected_value"] == 24
    assert rows[0]["projected_interval"][0] <= 24 <= rows[0]["projected_interval"][1]
    assert rows[0]["engine_version"] == "deterministic-scenario-v1"


def test_scenario_compare_discloses_workload_and_dependency_penalties():
    rows = scenario_compare(baseline=5, options=[{"name": "a", "confidence": 90}], workload={"team": 180}, dependencies=[{"status": "blocked"}, {"status": "overdue"}])
    assert rows[0]["workload_penalty"] > 0
    assert rows[0]["dependency_penalty"] == 10
    assert rows[0]["uncertainty"] > 10


def test_case_state_machine_allows_intake_to_council():
    case = SimpleNamespace(status="intake")
    require_case_transition(case, "council_review")


def test_case_state_machine_blocks_reopening_closed_case():
    case = SimpleNamespace(status="closed")
    with pytest.raises(ValueError):
        require_case_transition(case, "council_review")


def test_case_state_machine_allows_follow_up_council_review():
    case = SimpleNamespace(status="council_review")
    require_case_transition(case, "council_review")
    assert "council_review" in CASE_TRANSITIONS["council_review"]


def test_state_machine_documented_closure_path():
    assert "closed" in CASE_TRANSITIONS["mission_active"]


def test_access_policy_allows_owner():
    user = SimpleNamespace(id=uuid4(), role="xodim")
    assert can_access_case(SimpleNamespace(owner_id=user.id), user)


def test_access_policy_denies_unrelated_rahbar_and_employee():
    case = SimpleNamespace(owner_id=uuid4())
    assert not can_access_case(case, SimpleNamespace(id=uuid4(), role="rahbar"))
    assert not can_access_case(case, SimpleNamespace(id=uuid4(), role="xodim"))
    assert can_access_case(case, SimpleNamespace(id=uuid4(), role="super_admin"))

def test_restricted_council_forward_requires_same_department_and_clearance():
    department = uuid4()
    sender = SimpleNamespace(department_id=department)
    case = SimpleNamespace(sensitivity="restricted")
    assert can_forward_case_to(case, sender, SimpleNamespace(department_id=department, level=3))
    assert not can_forward_case_to(case, sender, SimpleNamespace(department_id=uuid4(), level=2))
    assert not can_forward_case_to(case, sender, SimpleNamespace(department_id=department, level=4))

def test_external_provider_is_disabled_for_protected_cases():
    assert allows_external_council(SimpleNamespace(sensitivity="internal"), True)
    assert not allows_external_council(SimpleNamespace(sensitivity="restricted"), True)
    assert not allows_external_council(SimpleNamespace(sensitivity="confidential"), True)

def test_legal_sources_are_tool_verified_and_lex_only():
    external = [
        {"url": "https://lex.uz/docs/123", "title": "Qonun"},
        {"url": "https://example.com/article", "title": "Blog"},
    ]
    supplied = [
        {"url": "https://lex.uz/docs/123"},
        {"url": "https://example.com/article"},
        {"url": "javascript:alert(1)"},
        {"url": "https://invented.example/fake"},
    ]
    assert trusted_finding_sources("legal", supplied, external) == [{"url": "https://lex.uz/docs/123", "title": "Qonun"}]

def test_chat_sort_accepts_old_naive_and_new_aware_timestamps():
    from datetime import datetime, timezone
    rows = [
        {"id": "new", "created_at": datetime(2026, 8, 16, 12, 1, tzinfo=timezone.utc)},
        {"id": "old", "created_at": datetime(2026, 8, 16, 12, 0)},
    ]
    assert [row["id"] for row in sorted(rows, key=council_chat_sort_key)] == ["old", "new"]


@pytest.mark.asyncio
async def test_provider_adapter_uses_strict_json_mode_and_exposes_only_evidence_refs(monkeypatch):
    evidence = [SimpleNamespace(id=uuid4(), kind="task", label="T", excerpt="evidence text")]
    captured = {}

    def fake_complete(**kwargs):
        captured.update(kwargs)
        return '{"findings":[{"agent":"operations","statement":"Topildi","evidence_ids":[]}],"synthesis":{"statement":"Xulosa","open_questions":[]}}'

    monkeypatch.setattr(service, "complete", fake_complete)
    output = await service.provider_council_output(question="Nima bo‘ldi?", agent_keys=["operations"], evidence=evidence)
    assert output["synthesis"]["statement"] == "Xulosa"
    assert captured["json_mode"] is True
    assert str(evidence[0].id) in captured["user"]
    assert "chain of thought" in captured["user"]


@pytest.mark.asyncio
async def test_provider_adapter_rejects_non_json_schema(monkeypatch):
    monkeypatch.setattr(service, "complete", lambda **_: "[]")
    with pytest.raises(ValueError):
        await service.provider_council_output(question="Q", agent_keys=["operations"], evidence=[])


def test_source_problem_handoff_has_database_unique_index():
    from app.domains.ai_command_center.models import DecisionCase
    assert any(index.unique and "source_problem_id" in [column.name for column in index.columns] for index in DecisionCase.__table__.indexes)


@pytest.mark.asyncio
async def test_send_message_adapter_emits_exactly_one_resolved_recipient(monkeypatch):
    from app.orchestration import ai_actions
    recipient = SimpleNamespace(id=uuid4())
    sent = []

    async def active(_context, _raw):
        return recipient

    async def publish(_db, event):
        sent.append(event)

    monkeypatch.setattr(ai_actions, "_active_user", active)
    monkeypatch.setattr(ai_actions.notifier, "publish", publish)
    proposal = SimpleNamespace(payload={"recipient_id": str(recipient.id), "text": "Faqat sizga"}, case_id=uuid4(), id=uuid4())
    context = SimpleNamespace(proposal=proposal, actor=SimpleNamespace(id=uuid4()), db=object())
    result = await ai_actions.send_message(context)
    assert result["recipient_count"] == 1
    assert len(sent) == 1 and sent[0].user_id == recipient.id


@pytest.mark.asyncio
async def test_request_information_adapter_never_expands_department_or_all(monkeypatch):
    from app.orchestration import ai_actions
    recipient = SimpleNamespace(id=uuid4())
    sent = []
    async def active(_context, _raw): return recipient
    async def publish(_db, event): sent.append(event)
    monkeypatch.setattr(ai_actions, "_active_user", active)
    monkeypatch.setattr(ai_actions.notifier, "publish", publish)
    proposal = SimpleNamespace(payload={"recipient_id": str(recipient.id), "question": "Dalilni yuboring", "department_id": "must-not-expand"}, case_id=uuid4(), id=uuid4())
    await ai_actions.request_information(SimpleNamespace(proposal=proposal, actor=SimpleNamespace(id=uuid4()), db=object()))
    assert [event.user_id for event in sent] == [recipient.id]


@pytest.mark.asyncio
async def test_unregistered_action_adapter_fails_closed():
    from app.shared.ai_actions import AIActionContext, execute_action, reset_action_handlers
    reset_action_handlers()
    with pytest.raises(ValueError, match="No governed adapter"):
        await execute_action(AIActionContext(db=object(), proposal=SimpleNamespace(action_type="escalate_case"), actor=object()))


def test_schedule_and_escalation_are_unsafe_without_policy_adapter():
    assert not dry_run("schedule_meeting", {"title": "Majlis", "starts_at": "2026-01-01"})["safe_to_confirm"]
    assert not dry_run("escalate_case", {"target_user_id": "a"})["safe_to_confirm"]


def test_task_action_requires_exact_assignee_not_department_selector():
    result = dry_run("create_task", {"title": "Ish", "department_id": "d"})
    assert not result["safe_to_confirm"]
    assert result["missing_fields"] == ["assignee_id"]


class _FakeNested:
    async def __aenter__(self): return self
    async def __aexit__(self, *_args): return False


class _FakeDb:
    def __init__(self): self.rows = []
    def add(self, row): self.rows.append(row)
    async def flush(self): pass
    async def execute(self, _statement): return SimpleNamespace(scalar_one_or_none=lambda: None)
    def begin_nested(self): return _FakeNested()


@pytest.mark.asyncio
async def test_action_proposal_runs_governed_preflight_before_confirmation(monkeypatch):
    async def event(*_args, **_kwargs): return None
    async def preflight(_context): return {"recipient_name": "Komiljon Karimov", "recipient_count": 1}
    monkeypatch.setattr(service, "append_event", event)
    monkeypatch.setattr(service, "preflight_action", preflight)
    proposal = await service.propose_action(
        _FakeDb(), case=SimpleNamespace(id=uuid4()), actor_id=uuid4(), actor=SimpleNamespace(id=uuid4()),
        action_type="send_message", payload={"recipient_id": str(uuid4()), "text": "Salom"}, idempotency_key="preflight-pass",
    )
    assert proposal.dry_run["safe_to_confirm"] is True
    assert proposal.dry_run["recipient_name"] == "Komiljon Karimov"


@pytest.mark.asyncio
async def test_action_proposal_fails_closed_when_policy_preflight_denies(monkeypatch):
    async def event(*_args, **_kwargs): return None
    async def denied(_context): raise ValueError("TaskFlow denied")
    monkeypatch.setattr(service, "append_event", event)
    monkeypatch.setattr(service, "preflight_action", denied)
    proposal = await service.propose_action(
        _FakeDb(), case=SimpleNamespace(id=uuid4()), actor_id=uuid4(), actor=SimpleNamespace(id=uuid4()),
        action_type="create_task", payload={"assignee_id": str(uuid4()), "title": "Nazorat"}, idempotency_key="preflight-deny",
    )
    assert proposal.dry_run["safe_to_confirm"] is False
    assert proposal.dry_run["policy_context_missing"] == ["TaskFlow denied"]


@pytest.mark.asyncio
async def test_edited_action_reruns_preflight_and_fails_closed(monkeypatch):
    async def event(*_args, **_kwargs): return None
    async def denied(_context): raise ValueError("recipient inactive")
    monkeypatch.setattr(service, "append_event", event)
    monkeypatch.setattr(service, "preflight_action", denied)
    proposal = SimpleNamespace(
        id=uuid4(), case_id=uuid4(), action_type="send_message",
        status="proposed", version=1, payload={}, payload_hash="",
        dry_run={}, expires_at=None,
    )
    out = await service.edit_action(
        _FakeDb(), proposal=proposal, actor_id=uuid4(), actor=SimpleNamespace(id=uuid4()),
        payload={"recipient_id": str(uuid4()), "text": "Salom"}, reason="Qabul qiluvchi yangilandi",
    )
    assert out.dry_run["safe_to_confirm"] is False
    assert out.dry_run["policy_context_missing"] == ["recipient inactive"]


@pytest.mark.asyncio
async def test_adapter_failure_becomes_failed_receipt(monkeypatch):
    from app.shared.ai_actions import register_action_handler
    from app.domains.ai_command_center.service import execute_confirmed_action
    async def broken(_context): raise RuntimeError("adapter down")
    async def event(*_args, **_kwargs): return None
    register_action_handler("broken_test", broken)
    monkeypatch.setattr(service, "append_event", event)
    proposal = SimpleNamespace(id=uuid4(), case_id=uuid4(), action_type="broken_test", status="executing", confirmed_at=None, payload_hash="h", version=1, execution_attempts=1, receipt=None)
    out = await execute_confirmed_action(_FakeDb(), proposal=proposal, actor=SimpleNamespace(id=uuid4()))
    assert out.status == "failed" and out.receipt["state"] == "FAILED"


@pytest.mark.asyncio
async def test_duplicate_successful_confirm_is_idempotent_without_execution():
    from app.domains.ai_command_center.service import confirm_action
    proposal = SimpleNamespace(status="succeeded", payload_hash="a" * 64, version=1)
    out = await confirm_action(_FakeDb(), proposal=proposal, actor_id=uuid4(), expected_payload_hash="a" * 64, expected_version=1)
    assert out is proposal


@pytest.mark.asyncio
async def test_task_adapter_enforces_taskflow_policy_before_creating_task(monkeypatch):
    from app.orchestration import ai_actions
    from app.domains.taskflow import service as flow_service
    async def active(_context, _raw): return SimpleNamespace(id=uuid4(), assignment_locked=False)
    async def reject(*_args, **_kwargs): raise ValueError("TaskFlow denied")
    monkeypatch.setattr(ai_actions, "_active_user", active)
    monkeypatch.setattr(flow_service, "validate_assignment", reject)
    proposal = SimpleNamespace(payload={"title": "Ish", "assignee_id": str(uuid4())}, case_id=uuid4(), id=uuid4())
    with pytest.raises(ValueError, match="TaskFlow denied"):
        await ai_actions.create_task(SimpleNamespace(proposal=proposal, actor=SimpleNamespace(id=uuid4(), department_id=None), db=_FakeDb()))
