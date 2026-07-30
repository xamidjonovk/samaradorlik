"""MAX_TOKENS truncation handling in the VO Gemini client.

Regression cover for: a long recording produced more tasks than
max_output_tokens allowed, Gemini cut the JSON mid-string, and json.loads
surfaced "Unterminated string starting at: line 1 column 738 (char 737)" to
the user instead of a diagnosable cause.

Pure unit tests against _loads_checked / _finish_reason — no Gemini call, no DB.
"""
from __future__ import annotations

import json

import pytest

from app.domains.virtual_office.gemini import (
    GeminiOutputTooLong,
    _finish_reason,
    _loads_checked,
)

# What a truncated multi-task response actually looks like: valid JSON prefix,
# cut mid-string, no closing quote/brace.
TRUNCATED = '{"summary": "Yigilish xulosasi", "tasks": [{"title": "Hisobot tay'


class _Candidate:
    def __init__(self, finish_reason):
        self.finish_reason = finish_reason


class _Resp:
    def __init__(self, finish_reason, text):
        self.candidates = [_Candidate(finish_reason)]
        self.text = text


class _NoCandidates:
    candidates: list = []
    text = '{"summary": "s", "tasks": []}'


# google-genai has surfaced finish_reason both as a bare enum name and as a
# repr-style "FinishReason.MAX_TOKENS"; both must be caught.
@pytest.mark.parametrize(
    "reason", ["MAX_TOKENS", "FinishReason.MAX_TOKENS"]
)
def test_truncated_raises_typed_error(reason):
    with pytest.raises(GeminiOutputTooLong):
        _loads_checked(_Resp(reason, TRUNCATED))


def test_truncated_does_not_leak_json_decode_error():
    """The caller keys on the typed error; a raw JSONDecodeError would slip
    through the generic handler and reach the user as before."""
    try:
        _loads_checked(_Resp("MAX_TOKENS", TRUNCATED))
    except GeminiOutputTooLong:
        pass
    except json.JSONDecodeError:  # pragma: no cover - the bug being fixed
        pytest.fail("JSONDecodeError leaked instead of GeminiOutputTooLong")


def test_normal_stop_response_parses():
    resp = _Resp("FinishReason.STOP", '{"summary": "s", "tasks": []}')
    assert _loads_checked(resp) == {"summary": "s", "tasks": []}


def test_missing_candidates_does_not_crash():
    """Absent finish_reason must fall through to normal parsing, not blow up."""
    assert _finish_reason(_NoCandidates()) == ""
    assert _loads_checked(_NoCandidates()) == {"summary": "s", "tasks": []}


def test_empty_text_yields_empty_dict():
    assert _loads_checked(_Resp("FinishReason.STOP", "")) == {}
