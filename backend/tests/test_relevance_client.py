"""Focused tests for OpenAI response-relevance analysis."""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import types

import pytest


_TOUCHED = [
    "app",
    "app.shared",
    "app.shared.core",
    "app.shared.core.config",
    "app.shared.openai_client",
]


@pytest.fixture(autouse=True)
def _restore_sys_modules():
    saved = {key: sys.modules.get(key) for key in _TOUCHED}
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = value


def _load_client(payload: str, threshold: int = 50):
    for package in ("app", "app.shared", "app.shared.core"):
        module = types.ModuleType(package)
        module.__path__ = []
        sys.modules[package] = module

    config_module = types.ModuleType("app.shared.core.config")
    config_module.settings = types.SimpleNamespace(RELEVANCE_THRESHOLD=threshold)
    sys.modules["app.shared.core.config"] = config_module

    openai_module = types.ModuleType("app.shared.openai_client")

    class OpenAIAPIError(RuntimeError):
        retryable = False

    openai_module.OpenAIAPIError = OpenAIAPIError
    openai_module.complete = lambda **kwargs: payload
    sys.modules["app.shared.openai_client"] = openai_module

    path = (
        pathlib.Path(__file__).resolve().parent.parent
        / "app/domains/task_analysis/relevance_client.py"
    )
    spec = importlib.util.spec_from_file_location("relevance_client_isolated", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TASK_CONTEXT = {
    "title": "Write Q3 report",
    "description": "Summarize sales for Q3.",
}


def test_relevant_verdict():
    module = _load_client(json.dumps({
        "relevance_score": 88,
        "reasoning": "Covers Q3 sales thoroughly.",
        "missing_aspects": [],
    }))
    result = module.analyze_relevance(TASK_CONTEXT, "Q3 sales summary", files=[])
    assert result.relevance_score == 88
    assert result.verdict == "relevant"


def test_irrelevant_verdict_and_missing_aspects():
    module = _load_client(json.dumps({
        "relevance_score": 12,
        "reasoning": "The response is unrelated.",
        "missing_aspects": ["Q3 sales figures"],
    }))
    result = module.analyze_relevance(TASK_CONTEXT, "I ordered pizza.", files=[])
    assert result.verdict == "irrelevant"
    assert result.missing_aspects == ["Q3 sales figures"]


def test_threshold_and_score_clamping():
    module = _load_client(json.dumps({"relevance_score": 150, "reasoning": "ok"}))
    result = module.analyze_relevance(TASK_CONTEXT, "response", files=[])
    assert result.relevance_score == 100
    assert result.verdict == "relevant"


def test_invalid_response_is_permanent():
    module = _load_client("not-json")
    with pytest.raises(module.PermanentAnalysisError):
        module.analyze_relevance(TASK_CONTEXT, "response", files=[])


def test_attached_file_is_passed_to_openai(tmp_path):
    module = _load_client(json.dumps({"relevance_score": 70, "reasoning": "ok"}))
    captured = {}
    module.complete = lambda **kwargs: captured.update(kwargs) or json.dumps({
        "relevance_score": 70,
        "reasoning": "ok",
    })
    attachment = tmp_path / "evidence.pdf"
    attachment.write_bytes(b"pdf-data")
    module.analyze_relevance(
        TASK_CONTEXT,
        "response",
        files=[module.ResponseFile(path=attachment, mime_type="application/pdf")],
    )
    assert captured["files"] == [("evidence.pdf", "application/pdf", b"pdf-data")]
