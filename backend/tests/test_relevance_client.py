"""Unit tests for the Gemini response-relevance client (samaradorlik-6fo.2).

Runs without google-genai installed — google.genai + app.shared.core.config
are stubbed at import time (same sys.modules pattern as test_stt_worker.py).
The relevance_client module is loaded in isolation by path so importing the
whole app package is not required.

Covers:
- relevant JSON → verdict "relevant"
- irrelevant JSON (low score) → verdict "irrelevant"
- verdict derives from RELEVANCE_THRESHOLD, not from the model
- markdown-fenced JSON is tolerated
- empty text → PermanentAnalysisError after fallback
"""
from __future__ import annotations

import importlib.util
import json
import sys
import types
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest


# Keys this module overwrites in sys.modules. Snapshot + restore per test so we
# do not poison sibling test files (e.g. test_stt_worker) that share the process
# and rely on the real app.shared.core.config.
_TOUCHED = [
    "google", "google.genai", "google.genai.types",
    "app", "app.shared", "app.shared.core", "app.shared.core.config",
]


@pytest.fixture(autouse=True)
def _restore_sys_modules():
    saved = {k: sys.modules.get(k) for k in _TOUCHED}
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


# ---------------------------------------------------------------------------
# Stub heavy deps before loading relevance_client
# ---------------------------------------------------------------------------

def _inject_stubs(threshold: int = 50):
    google_mod = types.ModuleType("google")
    google_mod.__path__ = []
    sys.modules["google"] = google_mod

    genai_mod = types.ModuleType("google.genai")
    genai_mod.Client = MagicMock
    sys.modules["google.genai"] = genai_mod

    gtypes_mod = types.ModuleType("google.genai.types")
    gtypes_mod.UploadFileConfig = MagicMock
    gtypes_mod.GenerateContentConfig = MagicMock
    sys.modules["google.genai.types"] = gtypes_mod

    for pkg in ("app", "app.shared", "app.shared.core"):
        if pkg not in sys.modules:
            m = types.ModuleType(pkg)
            m.__path__ = []
            sys.modules[pkg] = m

    config_mod = types.ModuleType("app.shared.core.config")

    class _Settings:
        GEMINI_API_KEY = "test-key"
        GEMINI_BATCH_MODEL = "gemini-2.5-pro"
        GEMINI_BATCH_FALLBACK_MODEL = "gemini-2.5-flash"
        RELEVANCE_THRESHOLD = threshold

    config_mod.settings = _Settings()
    sys.modules["app.shared.core.config"] = config_mod


def _load_client():
    import pathlib
    path = (
        pathlib.Path(__file__).resolve().parent.parent
        / "app" / "domains" / "task_analysis" / "relevance_client.py"
    )
    spec = importlib.util.spec_from_file_location("relevance_client_isolated", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _fake_response(payload: str):
    return SimpleNamespace(
        text=payload,
        usage_metadata=None,
        candidates=[SimpleNamespace(finish_reason="STOP", safety_ratings=None)],
    )


def _patch_generate(mod, payload: str):
    """Make the isolated module's client return the given JSON payload."""
    fake_models = MagicMock()
    fake_models.generate_content = MagicMock(return_value=_fake_response(payload))
    fake_client = SimpleNamespace(models=fake_models, files=MagicMock())
    mod._get_gemini_client = lambda: fake_client
    return fake_client


TASK_CTX = {"title": "Write Q3 report", "description": "Summarize sales for Q3."}


def test_relevant_verdict():
    _inject_stubs(threshold=50)
    mod = _load_client()
    _patch_generate(mod, json.dumps({
        "relevance_score": 88,
        "reasoning": "Covers Q3 sales thoroughly.",
        "missing_aspects": [],
    }))

    out = mod.analyze_relevance(TASK_CTX, "Here is the Q3 sales summary...", files=[])
    assert out.relevance_score == 88
    assert out.verdict == "relevant"
    assert out.reasoning


def test_irrelevant_verdict():
    _inject_stubs(threshold=50)
    mod = _load_client()
    _patch_generate(mod, json.dumps({
        "relevance_score": 12,
        "reasoning": "Response is about a lunch order, not the report.",
        "missing_aspects": ["Q3 sales figures", "summary"],
    }))

    out = mod.analyze_relevance(TASK_CTX, "I ordered pizza.", files=[])
    assert out.relevance_score == 12
    assert out.verdict == "irrelevant"
    assert "Q3 sales figures" in out.missing_aspects


def test_verdict_uses_threshold_not_model():
    # Score 50 with threshold 50 → relevant (>=). Score 49 → irrelevant.
    _inject_stubs(threshold=50)
    mod = _load_client()
    _patch_generate(mod, json.dumps({"relevance_score": 50, "reasoning": "borderline"}))
    assert mod.analyze_relevance(TASK_CTX, "x", files=[]).verdict == "relevant"

    _patch_generate(mod, json.dumps({"relevance_score": 49, "reasoning": "borderline"}))
    assert mod.analyze_relevance(TASK_CTX, "x", files=[]).verdict == "irrelevant"


def test_markdown_fenced_json_tolerated():
    _inject_stubs(threshold=50)
    mod = _load_client()
    fenced = "```json\n" + json.dumps({"relevance_score": 70, "reasoning": "ok"}) + "\n```"
    _patch_generate(mod, fenced)
    assert mod.analyze_relevance(TASK_CTX, "x", files=[]).relevance_score == 70


def test_score_clamped():
    _inject_stubs(threshold=50)
    mod = _load_client()
    _patch_generate(mod, json.dumps({"relevance_score": 150, "reasoning": "ok"}))
    assert mod.analyze_relevance(TASK_CTX, "x", files=[]).relevance_score == 100


def test_empty_text_raises_permanent(monkeypatch):
    _inject_stubs(threshold=50)
    mod = _load_client()
    monkeypatch.setattr(mod.time, "sleep", lambda *_: None)  # no backoff wait
    # Empty text on both primary and fallback → PermanentAnalysisError.
    _patch_generate(mod, "")
    with pytest.raises(mod.PermanentAnalysisError):
        mod.analyze_relevance(TASK_CTX, "x", files=[])
