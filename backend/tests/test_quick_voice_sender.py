"""Tezkor ovozli topshiriq Telegram transportining DBsiz unit testlari."""
from unittest.mock import AsyncMock
import uuid

import pytest

from app.domains.telegram import sender
from app.celery.tasks.quick_voice_task import _caption_details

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


async def test_audio_and_image_are_sent_in_one_document_group(monkeypatch):
    user_id = uuid.uuid4()
    post = AsyncMock(return_value=[7001, 7002])
    monkeypatch.setattr(sender.settings, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(sender, "_chat_id_for", AsyncMock(return_value=500119))
    monkeypatch.setattr(sender, "_post_document_group", post)

    result = await sender.send_audio_with_attachments_to_user(
        AsyncMock(),
        user_id=user_id,
        audio=b"voice-bytes",
        audio_filename="voice.webm",
        audio_mime_type="audio/webm",
        attachments=[(b"image-bytes", "dalil.jpg", "image/jpeg")],
        caption="Kimdan: Rahbar",
        reply_markup={"inline_keyboard": []},
    )

    assert result == {
        "skipped": False,
        "sent": True,
        "message_id": 7001,
        "message_ids": [7001, 7002],
    }
    post.assert_awaited_once_with(
        500119,
        [
            (b"voice-bytes", "voice.webm", "audio/webm"),
            (b"image-bytes", "dalil.jpg", "image/jpeg"),
        ],
        caption="Kimdan: Rahbar",
        reply_markup={"inline_keyboard": []},
    )


async def test_document_group_uploads_every_item_as_document(monkeypatch):
    calls = []

    class FakeResponse:
        status_code = 200
        is_error = False

        def raise_for_status(self):
            return None

        def json(self):
            return {"result": [{"message_id": 8101}, {"message_id": 8102}]}

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, **kwargs):
            calls.append((url, kwargs))
            return FakeResponse()

    monkeypatch.setattr(sender.settings, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(sender.httpx, "AsyncClient", FakeClient)

    message_ids = await sender._post_document_group(
        500120,
        [
            (b"voice", "voice.webm", "audio/webm"),
            (b"image", "dalil.jpg", "image/jpeg"),
        ],
        caption="Topshiriq",
        reply_markup={"inline_keyboard": []},
    )

    assert message_ids == [8101, 8102]
    assert calls[0][0].endswith("/sendMediaGroup")
    media = sender.json.loads(calls[0][1]["data"]["media"])
    assert [item["type"] for item in media] == ["document", "document"]
    assert media[0]["media"] == "attach://document_0"
    assert media[1]["media"] == "attach://document_1"
    assert calls[0][1]["files"] == {
        "document_0": ("voice.webm", b"voice", "audio/webm"),
        "document_1": ("dalil.jpg", b"image", "image/jpeg"),
    }
    assert calls[1][0].endswith("/editMessageReplyMarkup")
    assert calls[1][1]["json"]["message_id"] == 8101


async def test_document_group_does_not_retry_media_when_markup_fails(monkeypatch):
    class FakeResponse:
        is_error = False

        def raise_for_status(self):
            return None

        def json(self):
            return {"result": [{"message_id": 8201}, {"message_id": 8202}]}

    class FakeClient:
        def __init__(self, **_kwargs):
            self.call_count = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, _url, **_kwargs):
            self.call_count += 1
            if self.call_count == 2:
                raise RuntimeError("markup transport failed")
            return FakeResponse()

    monkeypatch.setattr(sender.settings, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(sender.httpx, "AsyncClient", FakeClient)

    message_ids = await sender._post_document_group(
        500121,
        [
            (b"voice", "voice.webm", "audio/webm"),
            (b"image", "dalil.jpg", "image/jpeg"),
        ],
        caption="Topshiriq",
        reply_markup={"inline_keyboard": []},
    )

    assert message_ids == [8201, 8202]


async def test_image_attachment_is_sent_as_telegram_attachment(monkeypatch):
    user_id = uuid.uuid4()
    post = AsyncMock(return_value=54321)
    monkeypatch.setattr(sender.settings, "TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setattr(sender, "_chat_id_for", AsyncMock(return_value=500118))
    monkeypatch.setattr(sender, "_post_attachment", post)

    result = await sender.send_attachment_to_user(
        AsyncMock(),
        user_id=user_id,
        content=b"image-bytes",
        filename="dalil.jpg",
        mime_type="image/jpeg",
    )

    assert result == {"skipped": False, "sent": True, "message_id": 54321}
    post.assert_awaited_once_with(
        500118,
        b"image-bytes",
        filename="dalil.jpg",
        mime_type="image/jpeg",
        force_document=False,
    )


async def test_voice_caption_separates_note_from_generic_attachment_label():
    details = _caption_details(
        "Ovoz tahlil qilinmoqda…\n\nYozma izoh:\n<b>Shoshilinch</b>",
        ["dalil.jpg", "hisobot.pdf"],
    )

    assert "&lt;b&gt;Shoshilinch&lt;/b&gt;" in details
    assert "\n\n📎 Biriktirilgan fayllar" in details
    assert "dalil.jpg" not in details
    assert "hisobot.pdf" not in details
