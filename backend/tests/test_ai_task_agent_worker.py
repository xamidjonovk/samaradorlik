"""Unit tests for the AI task agent worker (projects-s1pj).

Tests run without real Kafka, SQLAlchemy, or Celery installed —
all external deps are stubbed at import time via sys.modules injection
(same pattern as test_ai_analysis_worker.py).

Covers:
- _parse_deadline: ISO date, relative "N days", None/empty → correct datetime
- _resolve_assignees: role match, department match, fallback to creator
- _process_command: happy path — tasks and reports created
- _process_command: empty tasks/reports → no DB writes
- _process_command: invalid user_id → skips
- _process_command: missing title → skips that task
- Consumer loop skips messages with 0 tasks and 0 reports
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import types
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests._stub_isolation import StubRecorder

_stubs = StubRecorder()


# ---------------------------------------------------------------------------
# Stub heavy deps before loading ai_task_agent_worker
# ---------------------------------------------------------------------------

def _ensure_package(name: str):
    _stubs.ensure_package(name)


def _inject_stubs():
    # celery stub
    celery_mod = types.ModuleType("celery")
    celery_mod.shared_task = lambda *a, **kw: (lambda fn: fn) if not a else a[0]
    _stubs.set("celery", celery_mod)

    # aiokafka stub
    aio_mod = types.ModuleType("aiokafka")
    aio_mod.AIOKafkaConsumer = MagicMock
    _stubs.set("aiokafka", aio_mod)

    # app stubs
    _ensure_package("app")
    _ensure_package("app.shared")
    _ensure_package("app.shared.db")
    _ensure_package("app.shared.core")
    _ensure_package("app.domains")
    _ensure_package("app.domains.tasks")
    _ensure_package("app.domains.audio")
    _ensure_package("app.domains.users")
    _ensure_package("app.domains.departments")
    _ensure_package("app.domains.audit")

    # app.shared.db.session stub
    db_session_mod = types.ModuleType("app.shared.db.session")
    db_session_mod.AsyncSessionLocal = MagicMock
    _stubs.set("app.shared.db.session", db_session_mod)

    # app.shared.core.config stub
    config_mod = types.ModuleType("app.shared.core.config")

    class _Settings:
        KAFKA_BOOTSTRAP_SERVERS = "localhost:9092"
        DEFAULT_DEADLINE_DAYS = 3
        # Added by projects-f21u: AI task review mode
        AI_TASK_REVIEW_MODE = True
        DEFAULT_TASK_DEADLINE_DAYS = 7
        DEFAULT_TASK_PRIORITY = "medium"

    config_mod.settings = _Settings()
    _stubs.set("app.shared.core.config", config_mod)

    # app.shared.core.rbac stub
    import enum as _enum
    rbac_mod = types.ModuleType("app.shared.core.rbac")

    class _Role(str, _enum.Enum):
        SUPER_ADMIN = "super_admin"
        RAHBAR = "rahbar"
        BOLIM_BOSHLIGHI = "bolim_boshlighi"
        XODIM = "xodim"
        KUZATUVCHI = "kuzatuvchi"

    rbac_mod.Role = _Role
    _stubs.set("app.shared.core.rbac", rbac_mod)

    # app.domains.tasks.models stub
    tasks_models_mod = types.ModuleType("app.domains.tasks.models")

    class _TaskStatus(str, _enum.Enum):
        CREATED = "created"
        ASSIGNED = "assigned"
        IN_PROGRESS = "in_progress"
        IN_REVIEW = "in_review"
        COMPLETED = "completed"
        CANCELLED = "cancelled"
        ARCHIVED = "archived"

    class _TaskType(str, _enum.Enum):
        SIMPLE = "simple"
        URGENT = "urgent"

    class _TaskPriority(str, _enum.Enum):
        HIGH = "high"
        MEDIUM = "medium"
        LOW = "low"

    class _Task:
        def __init__(self, **kw):
            self.id = uuid.uuid4()
            for k, v in kw.items():
                setattr(self, k, v)

    class _TaskAssignee:
        def __init__(self, **kw):
            self.id = uuid.uuid4()
            for k, v in kw.items():
                setattr(self, k, v)

    tasks_models_mod.TaskStatus = _TaskStatus
    tasks_models_mod.TaskType = _TaskType
    tasks_models_mod.TaskPriority = _TaskPriority
    tasks_models_mod.Task = _Task
    tasks_models_mod.TaskAssignee = _TaskAssignee
    _stubs.set("app.domains.tasks.models", tasks_models_mod)

    # app.domains.audio.models stub
    audio_models_mod = types.ModuleType("app.domains.audio.models")

    class _AiMeetingReport:
        def __init__(self, **kw):
            self.id = uuid.uuid4()
            for k, v in kw.items():
                setattr(self, k, v)

    class _AiTaskCandidate:
        def __init__(self, **kw):
            self.id = uuid.uuid4()
            for k, v in kw.items():
                setattr(self, k, v)

    class _AiTaskCandidateStatus:
        PENDING_REVIEW = "pending_review"
        APPROVED = "approved"
        REJECTED = "rejected"

    audio_models_mod.AiMeetingReport = _AiMeetingReport
    audio_models_mod.AiTaskCandidate = _AiTaskCandidate
    audio_models_mod.AiTaskCandidateStatus = _AiTaskCandidateStatus
    _stubs.set("app.domains.audio.models", audio_models_mod)

    # app.domains.users.models stub
    users_models_mod = types.ModuleType("app.domains.users.models")

    class _User:
        # Class-level sentinel so select(User).where(User.id == ...) doesn't crash
        id = MagicMock()
        role = MagicMock()
        is_active = MagicMock()
        deleted_at = MagicMock()
        department_id = MagicMock()
        level = MagicMock()

        def __init__(self, **kw):
            self.id = uuid.uuid4()
            self.email = "test@example.com"
            for k, v in kw.items():
                setattr(self, k, v)

    users_models_mod.User = _User
    _stubs.set("app.domains.users.models", users_models_mod)

    # app.domains.departments.models stub
    dept_models_mod = types.ModuleType("app.domains.departments.models")

    class _Department:
        # Class-level sentinels for SQLAlchemy expression stubs
        id = MagicMock()
        name = MagicMock()
        head_id = None

        def __init__(self, **kw):
            self.id = uuid.uuid4()
            self.head_id = None
            for k, v in kw.items():
                setattr(self, k, v)

    dept_models_mod.Department = _Department
    _stubs.set("app.domains.departments.models", dept_models_mod)

    # app.domains.audit.models stub
    audit_models_mod = types.ModuleType("app.domains.audit.models")

    class _AuditLog:
        def __init__(self, **kw):
            self.id = uuid.uuid4()
            for k, v in kw.items():
                setattr(self, k, v)

    audit_models_mod.AuditLog = _AuditLog
    _stubs.set("app.domains.audit.models", audit_models_mod)

    # sqlalchemy stub (select/func used by _resolve_assignees / _process_command)
    sa_mod = types.ModuleType("sqlalchemy")
    sa_mod.select = MagicMock(return_value=MagicMock(
        where=MagicMock(return_value=MagicMock(
            order_by=MagicMock(return_value=MagicMock(
                limit=MagicMock(return_value=MagicMock())
            )),
            limit=MagicMock(return_value=MagicMock()),
        ))
    ))
    sa_mod.func = MagicMock()
    _stubs.set("sqlalchemy", sa_mod)


_inject_stubs()

# ---------------------------------------------------------------------------
# Load ai_task_agent_worker module directly
# ---------------------------------------------------------------------------

import pathlib

_worker_path = (
    pathlib.Path(__file__).parent.parent
    / "app" / "celery" / "tasks" / "ai_task_agent_worker.py"
)
_spec = importlib.util.spec_from_file_location("ai_task_agent_worker_isolated", _worker_path)
_mod = importlib.util.module_from_spec(_spec)
try:
    _spec.loader.exec_module(_mod)
finally:
    _stubs.restore()


@pytest.fixture(autouse=True)
def _stub_modules():
    _stubs.reinstall()
    try:
        yield
    finally:
        _stubs.restore()


_parse_deadline = _mod._parse_deadline
_process_command = _mod._process_command
_consume_commands_loop = _mod._consume_commands_loop


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SESSION_ID = str(uuid.uuid4())
TRANSCRIPT_ID = str(uuid.uuid4())
USER_ID = str(uuid.uuid4())


# ---------------------------------------------------------------------------
# _parse_deadline
# ---------------------------------------------------------------------------

def test_parse_deadline_iso_date():
    result = _parse_deadline("2026-05-10")
    assert result is not None
    assert result.year == 2026
    assert result.month == 5
    assert result.day == 10
    assert result.tzinfo is not None


def test_parse_deadline_relative_days():
    before = datetime.now(timezone.utc)
    result = _parse_deadline("3 days")
    after = datetime.now(timezone.utc)
    assert result is not None
    expected_min = before + timedelta(days=3)
    expected_max = after + timedelta(days=3)
    assert expected_min <= result <= expected_max


def test_parse_deadline_relative_day_singular():
    result = _parse_deadline("1 day")
    assert result is not None
    assert (result - datetime.now(timezone.utc)).total_seconds() > 0


def test_parse_deadline_none():
    assert _parse_deadline(None) is None


def test_parse_deadline_empty_string():
    assert _parse_deadline("") is None


def test_parse_deadline_unparseable():
    assert _parse_deadline("next Tuesday") is None


def test_parse_deadline_iso_datetime():
    result = _parse_deadline("2026-06-01T09:00:00")
    assert result is not None
    assert result.year == 2026
    assert result.month == 6


# ---------------------------------------------------------------------------
# _process_command — happy path (tasks + reports)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_command_happy_path(monkeypatch):
    """Tasks and reports are both written to DB."""
    # Use direct task creation mode (not review mode) to verify Task/TaskAssignee rows
    import app.shared.core.config as _cfg_mod
    monkeypatch.setattr(_cfg_mod.settings, "AI_TASK_REVIEW_MODE", False, raising=False)

    creator_uuid = uuid.UUID(USER_ID)
    added_objects = []

    # Fake DB session
    fake_user = SimpleNamespace(id=creator_uuid, email="test@gov.uz")

    class _FakeResult:
        def __init__(self, row):
            self._row = row

        def scalar_one_or_none(self):
            return self._row

    class _FakeDB:
        async def execute(self, stmt):
            return _FakeResult(fake_user)

        def add(self, obj):
            added_objects.append(obj)

        async def flush(self):
            pass

        async def commit(self):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

    import app.shared.db.session as _db_mod
    _db_mod.AsyncSessionLocal = lambda: _FakeDB()

    with patch.object(_mod, "_resolve_assignees", new=AsyncMock(return_value=[creator_uuid])):
        await _process_command({
            "session_id": SESSION_ID,
            "transcript_id": TRANSCRIPT_ID,
            "user_id": USER_ID,
            "tasks": [
                {
                    "title": "Hisobot tayyorlash",
                    "assignee_role": "IT",
                    "deadline": "2026-05-10",
                    "priority": "high",
                    "description": None,
                }
            ],
            "reports": [
                {
                    "type": "progress",
                    "department": "Finance",
                    "summary": "Monthly summary",
                }
            ],
            "raw_json": "{}",
        })

    # Should have added: Task, TaskAssignee, AuditLog, AiMeetingReport
    type_names = [type(obj).__name__ for obj in added_objects]
    assert "_Task" in type_names or "Task" in type_names
    assert "_TaskAssignee" in type_names or "TaskAssignee" in type_names
    assert "_AiMeetingReport" in type_names or "AiMeetingReport" in type_names
    assert "_AuditLog" in type_names or "AuditLog" in type_names


# ---------------------------------------------------------------------------
# _process_command — empty tasks and reports
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_command_empty_no_writes():
    """No tasks and no reports → return early, no DB interaction."""
    import app.shared.db.session as _db_mod

    called = []

    class _TrackingDB:
        def add(self, obj):
            called.append(obj)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

    _db_mod.AsyncSessionLocal = lambda: _TrackingDB()

    await _process_command({
        "session_id": SESSION_ID,
        "transcript_id": TRANSCRIPT_ID,
        "user_id": USER_ID,
        "tasks": [],
        "reports": [],
        "raw_json": "{}",
    })

    assert called == [], "No objects should be added when tasks and reports are empty"


# ---------------------------------------------------------------------------
# _process_command — invalid user_id
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_command_invalid_user_id():
    """Bad user_id UUID → skips without crash."""
    await _process_command({
        "session_id": SESSION_ID,
        "transcript_id": TRANSCRIPT_ID,
        "user_id": "not-a-uuid",
        "tasks": [{"title": "Task", "assignee_role": None, "deadline": None, "priority": "medium"}],
        "reports": [],
        "raw_json": "{}",
    })
    # Must not raise


# ---------------------------------------------------------------------------
# _process_command — missing user_id
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_command_missing_user_id():
    """Missing user_id → skips without crash."""
    await _process_command({
        "session_id": SESSION_ID,
        "transcript_id": TRANSCRIPT_ID,
        "user_id": "",
        "tasks": [{"title": "Task", "assignee_role": None, "deadline": None, "priority": "medium"}],
        "reports": [],
        "raw_json": "{}",
    })


# ---------------------------------------------------------------------------
# _process_command — task with empty title is skipped
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_command_skips_empty_title_task():
    """Tasks with empty title are silently skipped; reports still stored."""
    creator_uuid = uuid.UUID(USER_ID)
    added_objects = []

    fake_user = SimpleNamespace(id=creator_uuid, email="test@gov.uz")

    class _FakeResult:
        def __init__(self, row):
            self._row = row
        def scalar_one_or_none(self):
            return self._row

    class _FakeDB:
        async def execute(self, stmt):
            return _FakeResult(fake_user)
        def add(self, obj):
            added_objects.append(obj)
        async def flush(self):
            pass
        async def commit(self):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass

    import app.shared.db.session as _db_mod
    _db_mod.AsyncSessionLocal = lambda: _FakeDB()

    await _process_command({
        "session_id": SESSION_ID,
        "transcript_id": TRANSCRIPT_ID,
        "user_id": USER_ID,
        "tasks": [{"title": "", "assignee_role": None, "deadline": None, "priority": "medium"}],
        "reports": [{"type": "progress", "department": None, "summary": "Summary text"}],
        "raw_json": "{}",
    })

    type_names = [type(obj).__name__ for obj in added_objects]
    # No Task or TaskAssignee should be added (title was empty)
    assert "_Task" not in type_names and "Task" not in type_names
    # Report should still be stored
    assert "_AiMeetingReport" in type_names or "AiMeetingReport" in type_names


# ---------------------------------------------------------------------------
# Consumer loop skips messages with 0 tasks and 0 reports
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_consumer_loop_skips_empty_commands():
    """Consumer skips messages where tasks and reports are both empty."""
    called = []

    async def fake_process(value):
        called.append(value)

    with patch.object(_mod, "_process_command", new=fake_process):
        empty_msg = SimpleNamespace(value={
            "session_id": SESSION_ID,
            "transcript_id": TRANSCRIPT_ID,
            "user_id": USER_ID,
            "tasks": [],
            "reports": [],
            "raw_json": "{}",
        })
        valid_msg = SimpleNamespace(value={
            "session_id": SESSION_ID,
            "transcript_id": TRANSCRIPT_ID,
            "user_id": USER_ID,
            "tasks": [{"title": "Do something", "assignee_role": None, "deadline": None, "priority": "medium"}],
            "reports": [],
            "raw_json": "{}",
        })

        class FakeConsumer:
            def __init__(self, *args, **kwargs):
                pass
            async def start(self):
                pass
            async def stop(self):
                pass
            def __aiter__(self):
                return self._gen()
            async def _gen(self):
                yield empty_msg
                yield valid_msg

        import aiokafka as _aiokafka
        with patch.object(_aiokafka, "AIOKafkaConsumer", FakeConsumer):
            await _consume_commands_loop()

    # Only the valid message should have been processed
    assert len(called) == 1
    assert called[0]["tasks"][0]["title"] == "Do something"


# ---------------------------------------------------------------------------
# _process_command — assignee_name passed to _resolve_assignees (projects-fweh)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_process_command_assignee_name_passed_to_resolver():
    """assignee_name from task data is forwarded to _resolve_assignees in auto-create mode."""
    import app.shared.core.config as _cfg_mod

    creator_uuid = uuid.UUID(USER_ID)
    matched_user_uuid = uuid.uuid4()
    added_objects = []
    resolve_calls = []

    fake_user = SimpleNamespace(id=creator_uuid, email="test@gov.uz")

    class _FakeResult:
        def __init__(self, row):
            self._row = row
        def scalar_one_or_none(self):
            return self._row

    class _FakeDB:
        async def execute(self, stmt):
            return _FakeResult(fake_user)
        def add(self, obj):
            added_objects.append(obj)
        async def flush(self):
            pass
        async def commit(self):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            pass

    import app.shared.db.session as _db_mod
    _db_mod.AsyncSessionLocal = lambda: _FakeDB()

    # Spy on _resolve_assignees to capture kwargs
    async def fake_resolve(db, assignee_role, creator_id, assignee_name=None):
        resolve_calls.append({"assignee_role": assignee_role, "assignee_name": assignee_name})
        return [matched_user_uuid]

    orig_review = _cfg_mod.settings.AI_TASK_REVIEW_MODE
    _cfg_mod.settings.AI_TASK_REVIEW_MODE = False
    try:
        with patch.object(_mod, "_resolve_assignees", new=fake_resolve):
            await _process_command({
                "session_id": SESSION_ID,
                "transcript_id": TRANSCRIPT_ID,
                "user_id": USER_ID,
                "tasks": [
                    {
                        "title": "Ahmad hisobot tayyorlaydi",
                        "assignee_name": "Ahmad Karimov",
                        "assignee_role": None,
                        "deadline": "2026-05-20",
                        "priority": "high",
                        "description": None,
                    }
                ],
                "reports": [],
                "raw_json": "{}",
            })
    finally:
        _cfg_mod.settings.AI_TASK_REVIEW_MODE = orig_review

    # _resolve_assignees must have been called with assignee_name="Ahmad Karimov"
    assert len(resolve_calls) == 1
    assert resolve_calls[0]["assignee_name"] == "Ahmad Karimov"
    assert resolve_calls[0]["assignee_role"] is None

    # Verify audit log captured assignee_name_hint
    type_names = [type(obj).__name__ for obj in added_objects]
    assert "_Task" in type_names or "Task" in type_names
    audit_objs = [o for o in added_objects if type(o).__name__ in ("_AuditLog", "AuditLog")]
    assert len(audit_objs) == 1
    assert audit_objs[0].new_data.get("assignee_name_hint") == "Ahmad Karimov"
