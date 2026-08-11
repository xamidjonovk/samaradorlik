"""Dashboard editor request schema regressions."""

from app.domains.dashboard_files.schemas import SubmissionDashboardUpdate


def test_recompute_accepts_saved_prompt_longer_than_4000_characters():
    body = SubmissionDashboardUpdate(
        spec={"kpis": [], "highlights": [], "charts": [], "notes": [], "tables": []},
        save_to_item=False,
        persist=False,
        prompt_override="x" * 4001,
    )

    assert len(body.prompt_override or "") == 4001
