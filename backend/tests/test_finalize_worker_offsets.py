from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiokafka.structs import OffsetAndMetadata, TopicPartition

from app.celery.tasks.finalize_worker import (
    _commit_message,
    _seek_message_for_retry,
)


def _message(offset: int = 17):
    return SimpleNamespace(
        topic="audio.session.finalize",
        partition=2,
        offset=offset,
    )


@pytest.mark.asyncio
async def test_commit_message_commits_only_current_partition_next_offset():
    consumer = SimpleNamespace(commit=AsyncMock())
    msg = _message()

    await _commit_message(consumer, msg)

    consumer.commit.assert_awaited_once_with(
        {
            TopicPartition(msg.topic, msg.partition): OffsetAndMetadata(
                msg.offset + 1, ""
            )
        }
    )


def test_seek_message_retries_exact_failed_offset():
    consumer = SimpleNamespace(seek=MagicMock())
    msg = _message(offset=9)

    _seek_message_for_retry(consumer, msg)

    consumer.seek.assert_called_once_with(
        TopicPartition(msg.topic, msg.partition), msg.offset
    )
