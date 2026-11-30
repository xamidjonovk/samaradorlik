"""Role descriptions rendered into the VO Gemini member list.

Pure string-formatting tests against _format_members — no Gemini call, no DB.
"""
from __future__ import annotations

from app.domains.virtual_office.gemini import _format_members

_BASE = {
    "id": "11111111-1111-1111-1111-111111111111",
    "full_name": "Ali Valiyev",
    "role": "boshliq",
    "level": 3,
    "department_name": "Moliya",
}


def _member(**over):
    m = dict(_BASE)
    m.update(over)
    return m


def test_renders_both_labels():
    text, fallback = _format_members(
        [_member(role_description="Byudjet rejalashtirish",
                 role_description_self="Tender komissiyasi a'zosi")]
    )
    assert "Vazifasi: Byudjet rejalashtirish" in text
    assert "Qo'shimcha: Tender komissiyasi a'zosi" in text
    assert fallback == _BASE["id"]


def test_omits_missing_admin_label():
    text, _ = _format_members([_member(role_description_self="Qo'shimcha ish")])
    assert "Vazifasi:" not in text
    assert "Qo'shimcha: Qo'shimcha ish" in text


def test_omits_blank_labels():
    text, _ = _format_members([_member(role_description="  ", role_description_self=None)])
    assert "Vazifasi:" not in text
    assert "Qo'shimcha:" not in text
    # The pre-existing fields must survive untouched.
    assert "Ali Valiyev" in text
    assert "Daraja: 3" in text


def test_truncates_at_300_chars():
    text, _ = _format_members([_member(role_description="x" * 400)])
    assert "x" * 300 + "…" in text
    assert "x" * 301 not in text


def test_no_members_returns_empty():
    assert _format_members([]) == ("", None)
