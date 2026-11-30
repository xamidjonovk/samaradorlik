import uuid
from unittest.mock import AsyncMock

import pytest

from app.domains.audio.models import PipelineRunStatus
from app.domains.audio.pipeline_run import reset_retry_budget


@pytest.mark.asyncio
async def test_manual_retry_resets_automatic_retry_budget():
    db = AsyncMock()
    session_id = uuid.uuid4()

    await reset_retry_budget(db, session_id)

    statement = db.execute.await_args.args[0]
    params = statement.compile().params
    assert params["retry_count"] == 0
    assert params["status"] == PipelineRunStatus.PENDING
    assert params["error_reason"] is None
    assert params["completed_at"] is None
