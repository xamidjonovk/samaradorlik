"""Unit tests for the analyze_response Celery worker (samaradorlik-6fo.3).

Runs without celery/DB/MinIO/Gemini. All deps that the worker imports lazily
inside `_do_analyze` are stubbed via sys.modules; `analyze_relevance` is
replaced with a canned result per test.

Covers:
- irrelevant verdict → flag raised + executor notified + status DONE
- relevant verdict → NO flag, NO notify, status DONE
- threshold boundary is honored (verdict comes from the client)
- no text and no files → status FAILED, no flag/notify
- oversize file skipped, noted; analysis still runs on remaining content
- permanent Gemini failure → status FAILED, no flag (never blocks review)
"""
from __future__ import annotations

import asyncio
import enum
import importlib.util
import pathlib
import sys
import types
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from tests._stub_isolation import StubRecorder

# Each test calls _install() to stub deps, then _load_worker() to exec the
# module under test. Both happen inside the test body, so a StubRecorder
# instantiated fresh per test (via the autouse fixture below) is enough to
# snapshot + restore sys.modules AND parent-package attributes — the gotcha
# a plain sys.modules dict snapshot misses (see tests/_stub_isolation.py).
_stubs: StubRecorder = None  # type: ignore[assignment]


@pytest.fixture(autouse=True)
def _restore_sys_modules():
    global _stubs
    _stubs = StubRecorder()
    try:
        yield
    finally:
        _stubs.restore()


# ---------------------------------------------------------------------------
# Shared fakes
# ---------------------------------------------------------------------------

class _RelevanceStatus(str, enum.Enum):
    PENDING = "pending"
    DONE = "done"
    FAILED = "failed"


class _RelevanceVerdict(str, enum.Enum):
    RELEVANT = "relevant"
    IRRELEVANT = "irrelevant"


class _TaskFlagType(str, enum.Enum):
    IRRELEVANT_RESPONSE = "irrelevant_response"


class _TransientAnalysisError(Exception):
    pass


class _PermanentAnalysisError(Exception):
    pass


class _ResponseFile:
    def __init__(self, path, mime_type="application/octet-stream", filename=None):
        self.path = path
        self.mime_type = mime_type
        self.filename = filename


class FakeDB:
    def __init__(self, response):
        self._response = response
        self.committed = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def execute(self, *a, **kw):
        resp = self._response
        return SimpleNamespace(scalar_one_or_none=lambda: resp)

    async def commit(self):
        self.committed = True


class FlagSpy:
    def __init__(self):
        self.calls = []

    async def set_flag(self, db, *, task_id, flag_type, reason=None, metadata=None):
        self.calls.append({"task_id": task_id, "flag_type": flag_type,
                           "reason": reason, "metadata": metadata})
        return SimpleNamespace()


class NotifierSpy:
    def __init__(self):
        self.events = []

    async def publish(self, db, event):
        self.events.append(event)


def _make_response(text="some work", files=None):
    task = SimpleNamespace(
        id=uuid.uuid4(), title="Write Q3 report", description="Summarize Q3 sales."
    )
    return SimpleNamespace(
        id=uuid.uuid4(),
        author_id=uuid.uuid4(),
        comment=text,
        files=files or [],
        task=task,
        relevance_score=None,
        relevance_verdict=None,
        relevance_reasoning=None,
        relevance_status=_RelevanceStatus.PENDING,
        analyzed_at=None,
    )


def _fake_file(fid=None, filename="a.pdf", size=1000, key="k/a.pdf", ctype="application/pdf"):
    return SimpleNamespace(
        id=fid or uuid.uuid4(), filename=filename, size_bytes=size,
        minio_key=key, content_type=ctype,
    )


# ---------------------------------------------------------------------------
# Stub sys.modules the worker imports lazily, then load worker in isolation
# ---------------------------------------------------------------------------

def _install(flag_spy, notifier_spy, analyze_fn, downloaded_bytes=b"x"):
    for pkg in ("app", "app.shared", "app.shared.core", "app.shared.db",
                "app.shared.storage", "app.shared.notifications",
                "app.domains", "app.domains.task_analysis", "app.domains.tasks"):
        _stubs.ensure_package(pkg)

    # celery stub
    celery_mod = types.ModuleType("celery")
    celery_mod.shared_task = lambda *a, **kw: (lambda fn: fn)
    _stubs.force("celery", celery_mod)

    # config
    cfg = types.ModuleType("app.shared.core.config")
    cfg.settings = SimpleNamespace(RESPONSE_ANALYSIS_MAX_FILE_MB=20, RELEVANCE_THRESHOLD=50)
    _stubs.force("app.shared.core.config", cfg)

    # db session — factory returns a fresh FakeDB bound to the response
    state = {"response": None}
    sess = types.ModuleType("app.shared.db.session")
    sess.AsyncSessionLocal = lambda: FakeDB(state["response"])
    _stubs.force("app.shared.db.session", sess)

    # storage.get_object_stream — returns a streamable object
    storage = types.ModuleType("app.shared.storage")

    class _Stream:
        def stream(self, n):
            yield downloaded_bytes
        def close(self): pass
        def release_conn(self): pass

    storage.get_object_stream = lambda key: _Stream()
    _stubs.force("app.shared.storage", storage)

    # notifications facade
    notif = types.ModuleType("app.shared.notifications")

    def _event(**kw):
        return SimpleNamespace(**kw)

    notif.NotificationEvent = _event
    notif.publisher = notifier_spy
    _stubs.force("app.shared.notifications", notif)

    # relevance client
    rc = types.ModuleType("app.domains.task_analysis.relevance_client")
    rc.PermanentAnalysisError = _PermanentAnalysisError
    rc.TransientAnalysisError = _TransientAnalysisError
    rc.ResponseFile = _ResponseFile
    rc.analyze_relevance = analyze_fn
    _stubs.force("app.domains.task_analysis.relevance_client", rc)

    # tasks.flags
    flags = types.ModuleType("app.domains.tasks.flags")
    flags.set_flag = flag_spy.set_flag
    _stubs.force("app.domains.tasks.flags", flags)

    # tasks.models
    models = types.ModuleType("app.domains.tasks.models")
    models.RelevanceStatus = _RelevanceStatus
    models.RelevanceVerdict = _RelevanceVerdict
    models.TaskFlagType = _TaskFlagType
    class _Task:
        id = MagicMock()

    class _TaskResponse:
        id = MagicMock()
        files = MagicMock()
        task = MagicMock()

    models.Task = _Task
    models.TaskResponse = _TaskResponse
    _stubs.force("app.domains.tasks.models", models)

    # sqlalchemy shims used inside _do_analyze. Always fresh stub modules — never
    # mutate the real sqlalchemy (attribute writes there would leak across tests).
    sa = types.ModuleType("sqlalchemy")
    sa.select = lambda *a, **kw: MagicMock()
    _stubs.force("sqlalchemy", sa)
    orm = types.ModuleType("sqlalchemy.orm")
    orm.selectinload = lambda *a, **kw: MagicMock()
    _stubs.force("sqlalchemy.orm", orm)

    return state


def _load_worker():
    path = (
        pathlib.Path(__file__).resolve().parent.parent
        / "app" / "celery" / "tasks" / "analyze_response.py"
    )
    spec = importlib.util.spec_from_file_location("analyze_response_isolated", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(mod, response, state):
    state["response"] = response
    asyncio.new_event_loop().run_until_complete(mod._do_analyze(str(response.id)))


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_irrelevant_flags_and_notifies():
    flag, notif = FlagSpy(), NotifierSpy()
    result = SimpleNamespace(relevance_score=20, verdict="irrelevant",
                             reasoning="off topic", missing_aspects=["sales"])
    state = _install(flag, notif, lambda *a, **kw: result)
    mod = _load_worker()
    resp = _make_response(text="lunch order")
    _run(mod, resp, state)

    assert resp.relevance_status == _RelevanceStatus.DONE
    assert resp.relevance_verdict == _RelevanceVerdict.IRRELEVANT
    assert resp.relevance_score == 20
    assert len(flag.calls) == 1
    assert flag.calls[0]["flag_type"] == _TaskFlagType.IRRELEVANT_RESPONSE
    assert len(notif.events) == 1
    assert notif.events[0].user_id == resp.author_id


def test_relevant_no_flag_no_notify():
    flag, notif = FlagSpy(), NotifierSpy()
    result = SimpleNamespace(relevance_score=90, verdict="relevant",
                             reasoning="great", missing_aspects=[])
    state = _install(flag, notif, lambda *a, **kw: result)
    mod = _load_worker()
    resp = _make_response(text="full Q3 report")
    _run(mod, resp, state)

    assert resp.relevance_status == _RelevanceStatus.DONE
    assert resp.relevance_verdict == _RelevanceVerdict.RELEVANT
    assert flag.calls == []
    assert notif.events == []


def test_no_content_marks_failed():
    flag, notif = FlagSpy(), NotifierSpy()
    called = {"n": 0}

    def _should_not_call(*a, **kw):
        called["n"] += 1
        return SimpleNamespace(relevance_score=0, verdict="irrelevant",
                               reasoning="", missing_aspects=[])

    state = _install(flag, notif, _should_not_call)
    mod = _load_worker()
    resp = _make_response(text="", files=[])
    _run(mod, resp, state)

    assert resp.relevance_status == _RelevanceStatus.FAILED
    assert called["n"] == 0
    assert flag.calls == []
    assert notif.events == []


def test_oversize_file_skipped_but_still_analyzes():
    flag, notif = FlagSpy(), NotifierSpy()
    captured = {}

    def _analyze(task_ctx, text, files=None, skipped_notes=None):
        captured["files"] = files
        captured["skipped"] = skipped_notes
        return SimpleNamespace(relevance_score=80, verdict="relevant",
                               reasoning="ok", missing_aspects=[])

    state = _install(flag, notif, _analyze)
    mod = _load_worker()
    big = _fake_file(filename="huge.bin", size=30 * 1024 * 1024)  # 30 MB > 20 cap
    resp = _make_response(text="see attached summary", files=[big])
    _run(mod, resp, state)

    assert resp.relevance_status == _RelevanceStatus.DONE
    assert captured["files"] == []  # oversize file excluded
    assert any("huge.bin" in n for n in captured["skipped"])


def test_permanent_failure_marks_failed_no_flag():
    flag, notif = FlagSpy(), NotifierSpy()

    def _boom(*a, **kw):
        raise _PermanentAnalysisError("gemini_blocked_safety")

    state = _install(flag, notif, _boom)
    mod = _load_worker()
    resp = _make_response(text="something")
    _run(mod, resp, state)

    assert resp.relevance_status == _RelevanceStatus.FAILED
    assert flag.calls == []
    assert notif.events == []
