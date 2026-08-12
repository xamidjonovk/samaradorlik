import pytest

from app.domains.dashboard_files import analysis


@pytest.mark.asyncio
async def test_empty_ai_summary_retries_then_returns_editable_fallback(monkeypatch):
    calls = 0

    def empty_response(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        return ""

    monkeypatch.setattr(analysis, "_call_openai", empty_response)
    summary = await analysis.summarize(
        admin_prompt="Qisqa xulosa yoz",
        user_prompt=None,
        workbook={
            "sheet_names": ["Yanvar"],
            "total_rows": 2,
            "truncated": False,
            "text": "### VARAQ: Yanvar\nHudud,Reja\nToshkent,10",
        },
    )

    assert calls == 3
    assert "Yanvar" in summary
    assert "2 ta" in summary
