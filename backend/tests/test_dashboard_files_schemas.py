"""Dashboard editor request schema regressions."""

import pytest
from pydantic import ValidationError

from app.domains.dashboard_files.schemas import SubmissionDashboardUpdate


def test_recompute_accepts_saved_prompt_longer_than_4000_characters():
    body = SubmissionDashboardUpdate(
        spec={"kpis": [], "highlights": [], "charts": [], "notes": [], "tables": []},
        save_to_item=False,
        persist=False,
        prompt_override="x" * 4001,
    )

    assert len(body.prompt_override or "") == 4001


def test_dashboard_edit_accepts_a_title_and_enforces_database_length():
    body = SubmissionDashboardUpdate(
        spec={"kpis": [], "highlights": [], "charts": [], "notes": [], "tables": []},
        title="49. Amalga oshirilayotgan mikroloyihalar",
    )

    assert body.title == "49. Amalga oshirilayotgan mikroloyihalar"

    with pytest.raises(ValidationError):
        SubmissionDashboardUpdate(
            spec={"kpis": [], "highlights": [], "charts": [], "notes": [], "tables": []},
            title="x" * 256,
        )
