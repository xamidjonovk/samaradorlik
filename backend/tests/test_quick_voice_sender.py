"""Tezkor ovozli topshiriq Telegram transportining DBsiz unit testlari."""
from unittest.mock import AsyncMock
import uuid

import pytest

from app.domains.telegram import sender

pytestmark = pytest.mark.asyncio


async def test_audio_is_sent_with_sender_caption(monkeypatch):
    user_id = uuid.uuid4()
    post = AsyncMock(return_value=12345)
    monkeypatch.setattr(sender.settings, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(sender, "_chat_id_for", AsyncMock(return_value=500117))
    monkeypatch.setattr(sender, "_post_audio", post)

    result = await sender.send_audio_to_user(
        AsyncMock(),
        user_id=user_id,
        audio=b"voice-bytes",
        filename="voice.webm",
        mime_type="audio/webm",
        caption="Kimdan: Rahbar",
    )

    assert result == {"skipped": False, "sent": True, "message_id": 12345}
    post.assert_awaited_once_with(
        500117,
        b"voice-bytes",
        filename="voice.webm",
        mime_type="audio/webm",
        caption="Kimdan: Rahbar",
        reply_markup=None,
    )


async def test_audio_is_skipped_for_unlinked_user(monkeypatch):
    monkeypatch.setattr(sender.settings, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(sender, "_chat_id_for", AsyncMock(return_value=None))

    result = await sender.send_audio_to_user(
        AsyncMock(),
        user_id=uuid.uuid4(),
        audio=b"voice-bytes",
        filename="voice.webm",
        mime_type="audio/webm",
        caption="caption",
    )

    assert result == {"skipped": True, "reason": "not_linked"}
