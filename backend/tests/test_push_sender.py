"""Tests for FCM sender service (projects-07i).

firebase-admin is stubbed — we verify policy/quiet-hours/token-pruning logic
without hitting the real FCM transport.
"""
from __future__ import annotations

import sys
import types
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete

from app.shared.core.rbac import Role
from app.shared.db.session import AsyncSessionLocal
from app.domains.notifications.models import (
    DeviceToken,
    DevicePlatform,
    IOSInterruptionLevel,
    NotificationPolicy,
    PushPriority,
)
# Import the main app so every domain's models module loads — SQLAlchemy
# string-based relationships ('Department', 'Task', etc.) need every mapped
# class registered before the first query runs.
import app.main  # noqa: F401
from app.domains.users.models import User

pytestmark = pytest.mark.asyncio

# ---------------------------------------------------------------------------
# Stub firebase_admin so tests don't need real credentials.
# ---------------------------------------------------------------------------

class _StubResp:
    def __init__(self, success: bool, exception=None):
        self.success = success
        self.exception = exception
        self.message_id = "msg" if success else None

class _StubBatch:
    def __init__(self, responses):
        self.responses = responses
        self.success_count = sum(1 for r in responses if r.success)
        self.failure_count = sum(1 for r in responses if not r.success)

class _StubUnregistered(Exception):
    code = "UNREGISTERED"

class _StubInvalidArg(Exception):
    code = "INVALID_ARGUMENT"

class _StubInternalError(Exception):
    code = "INTERNAL"

_capture = {"msg": None}

def _install_firebase_stub(responses):
    """Install a fake firebase_admin.messaging module.

    responses: list[_StubResp] returned by send_each_for_multicast.
    """
    messaging = types.SimpleNamespace()

    class _MulticastMessage:
        def __init__(self, *, tokens, data=None, notification=None, android=None, apns=None):
            self.tokens = tokens
            self.data = data
            self.notification = notification
            self.android = android
            self.apns = apns

    class _Notification:
        def __init__(self, title=None, body=None):
            self.title = title
            self.body = body

    class _AndroidNotification:
        def __init__(self, *, title=None, body=None, channel_id=None, sound=None):
            self.title = title
            self.body = body
            self.channel_id = channel_id
            self.sound = sound

    class _AndroidConfig:
        def __init__(self, *, priority=None, ttl=None, notification=None):
            self.priority = priority
            self.ttl = ttl
            self.notification = notification

    class _Aps:
        def __init__(self, *, alert=None, sound=None, mutable_content=None):
            self.alert = alert
            self.sound = sound
            self.mutable_content = mutable_content

    class _ApsAlert:
        def __init__(self, *, title=None, body=None):
            self.title = title
            self.body = body

    class _APNSPayload:
        def __init__(self, *, aps=None, **extra):
            self.aps = aps
            self.extra = extra

    class _APNSConfig:
        def __init__(self, *, headers=None, payload=None):
            self.headers = headers
            self.payload = payload

    messaging.MulticastMessage = _MulticastMessage
    messaging.Notification = _Notification
    messaging.AndroidNotification = _AndroidNotification
    messaging.AndroidConfig = _AndroidConfig
    messaging.Aps = _Aps
    messaging.ApsAlert = _ApsAlert
    messaging.APNSPayload = _APNSPayload
    messaging.APNSConfig = _APNSConfig
    messaging.UnregisteredError = _StubUnregistered
    messaging.SenderIdMismatchError = type("SenderIdMismatchError", (Exception,), {"code": "SENDER_ID_MISMATCH"})

    def _send(msg):
        _capture["msg"] = msg
        return _StubBatch(responses)

    messaging.send_each_for_multicast = _send

    exceptions = types.SimpleNamespace()
    exceptions.InternalError = _StubInternalError
    exceptions.UnavailableError = type("UnavailableError", (Exception,), {})
    exceptions.DeadlineExceededError = type("DeadlineExceededError", (Exception,), {})
    exceptions.InvalidArgumentError = _StubInvalidArg
    exceptions.FirebaseError = Exception

    fake = types.ModuleType("firebase_admin")
    fake.messaging = messaging
    fake.exceptions = exceptions
    fake._apps = {"default": object()}  # pretend initialized
    fake.credentials = types.SimpleNamespace(Certificate=lambda _: None)
    fake.initialize_app = lambda *a, **k: None

    sys.modules["firebase_admin"] = fake
    sys.modules["firebase_admin.messaging"] = messaging
    sys.modules["firebase_admin.exceptions"] = exceptions
    return messaging

@pytest.fixture
def firebase_stub(monkeypatch):
    """Default stub: send returns whatever responses the test sets."""
    from app.domains.notifications import service as push_svc

    # Force _ensure_firebase to succeed without creds
    monkeypatch.setattr(push_svc, "_ensure_firebase", lambda: True)
    _capture["msg"] = None

    class _Handle:
        def __init__(self):
            self.messaging = None

        def set_responses(self, responses):
            self.messaging = _install_firebase_stub(responses)

        @property
        def captured(self):
            return _capture["msg"]

    handle = _Handle()
    yield handle

    for mod in ("firebase_admin", "firebase_admin.messaging", "firebase_admin.exceptions"):
        sys.modules.pop(mod, None)

# ---------------------------------------------------------------------------
# DB fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
async def user():
    uid = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(User(username=f"push_{uid.hex[:6]}", id=uid, email=f"push_{uid.hex[:6]}@t.test",
            full_name="Push User", hashed_password="x",
            role=Role.XODIM, score=0,
        ))
        await db.commit()
    yield uid
    async with AsyncSessionLocal() as db:
        await db.execute(delete(DeviceToken).where(DeviceToken.user_id == uid))
        await db.execute(delete(User).where(User.id == uid))
        await db.commit()

@pytest.fixture
async def scratch_policy():
    """Create/cleanup a test-only policy row we can mutate freely."""
    ev = f"test.push_{uuid.uuid4().hex[:6]}"
    async with AsyncSessionLocal() as db:
        db.add(NotificationPolicy(
            event_type=ev,
            enabled=True,
            priority=PushPriority.HIGH,
            ttl_seconds=3600,
            android_channel_id="tasks",
            ios_interruption_level=IOSInterruptionLevel.TIME_SENSITIVE,
        ))
        await db.commit()
    yield ev
    async with AsyncSessionLocal() as db:
        await db.execute(delete(NotificationPolicy).where(NotificationPolicy.event_type == ev))
        await db.commit()

async def _add_tokens(user_id: uuid.UUID, n: int = 2) -> list[uuid.UUID]:
    ids = []
    async with AsyncSessionLocal() as db:
        for i in range(n):
            d = DeviceToken(
                user_id=user_id,
                platform=DevicePlatform.IOS if i % 2 == 0 else DevicePlatform.ANDROID,
                fcm_token=f"tok_{uuid.uuid4().hex}",
            )
            db.add(d)
            await db.flush()
            ids.append(d.id)
        await db.commit()
    return ids

# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

async def test_disabled_policy_skips_send(user, scratch_policy, firebase_stub):
    from app.domains.notifications.service import send_to_user

    firebase_stub.set_responses([])
    async with AsyncSessionLocal() as db:
        policy = await db.get(NotificationPolicy, scratch_policy)
        policy.enabled = False
        await db.commit()

    await _add_tokens(user, 1)

    async with AsyncSessionLocal() as db:
        result = await send_to_user(
            db, user_id=user, event_type=scratch_policy,
            title="t", body="b", data={},
        )
    assert result == {"skipped": True, "reason": "policy_disabled"}
    assert firebase_stub.captured is None

async def test_no_devices_skips_send(user, scratch_policy, firebase_stub):
    from app.domains.notifications.service import send_to_user

    firebase_stub.set_responses([])
    async with AsyncSessionLocal() as db:
        result = await send_to_user(
            db, user_id=user, event_type=scratch_policy,
            title="t", body="b",
        )
    assert result["skipped"] is True
    assert result["reason"] == "no_devices"

async def test_multicast_applies_policy_fields(user, scratch_policy, firebase_stub):
    from app.domains.notifications.service import send_to_user

    firebase_stub.set_responses([_StubResp(True), _StubResp(True)])
    await _add_tokens(user, 2)

    async with AsyncSessionLocal() as db:
        result = await send_to_user(
            db, user_id=user, event_type=scratch_policy,
            title="Hello", body="World", data={"task_id": "abc"},
        )

    assert result == {"skipped": False, "sent": 2, "failed": 0, "revoked": 0}
    msg = firebase_stub.captured
    assert msg is not None
    assert len(msg.tokens) == 2
    assert msg.android.priority == "high"
    assert msg.android.ttl == timedelta(seconds=3600)
    # Channel id now rides inside `data` instead of AndroidConfig.notification
    # — Android push is data-only so the client can wake on every delivery
    # and write through Room before posting the tray entry itself.
    assert msg.android.notification is None
    assert msg.notification is None
    assert msg.data["android_channel_id"] == "tasks"
    assert msg.data["title"] == "Hello"
    assert msg.data["body"] == "World"
    assert msg.apns.headers["apns-push-type"] == "alert"
    assert msg.apns.headers["apns-priority"] == "10"
    assert msg.apns.payload.extra["interruption-level"] == "time_sensitive"
    assert msg.data["event_type"] == scratch_policy
    assert msg.data["task_id"] == "abc"

async def test_invalid_token_revokes_device(user, scratch_policy, firebase_stub):
    from app.domains.notifications.service import send_to_user

    firebase_stub.set_responses([
        _StubResp(True),
        _StubResp(False, _StubUnregistered("gone")),
    ])
    token_ids = await _add_tokens(user, 2)

    async with AsyncSessionLocal() as db:
        result = await send_to_user(
            db, user_id=user, event_type=scratch_policy,
            title="t", body="b",
        )

    assert result["sent"] == 1
    assert result["failed"] == 1
    assert result["revoked"] == 1

    async with AsyncSessionLocal() as db:
        dev2 = await db.get(DeviceToken, token_ids[1])
        assert dev2.revoked_at is not None
        dev1 = await db.get(DeviceToken, token_ids[0])
        assert dev1.revoked_at is None

async def test_quiet_hours_delays_via_celery(user, scratch_policy, firebase_stub, monkeypatch):
    """When inside quiet hours, no FCM call is made and the task is re-enqueued."""
    from app.domains.notifications import service as push_svc
    from app.celery.tasks import push as push_task_mod

    firebase_stub.set_responses([_StubResp(True)])
    await _add_tokens(user, 1)

    # Force the policy into a window that definitely contains "now"
    async with AsyncSessionLocal() as db:
        from zoneinfo import ZoneInfo
        now_hour = datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Tashkent")).hour
        p = await db.get(NotificationPolicy, scratch_policy)
        p.quiet_hours_start = now_hour
        p.quiet_hours_end = (now_hour + 1) % 24
        p.quiet_hours_respect = True
        await db.commit()

    # Capture apply_async instead of really queuing
    calls = []
    def _fake_apply_async(**kwargs):
        calls.append(kwargs)
    monkeypatch.setattr(push_task_mod.send_push_task, "apply_async", _fake_apply_async)

    async with AsyncSessionLocal() as db:
        result = await push_svc.send_to_user(
            db, user_id=user, event_type=scratch_policy,
            title="t", body="b",
        )

    assert result["skipped"] is True
    assert result["reason"] == "quiet_hours"
    assert result["delayed_seconds"] > 0
    assert len(calls) == 1
    kw = calls[0]["kwargs"]
    assert kw["_bypass_quiet_hours"] is True
    assert kw["event_type"] == scratch_policy
    # No direct FCM call
    assert firebase_stub.captured is None

async def test_quiet_hours_skip_when_disabled(user, scratch_policy, firebase_stub):
    """skip_quiet_hours=True (set by delayed re-enqueue) sends immediately."""
    from app.domains.notifications.service import send_to_user

    firebase_stub.set_responses([_StubResp(True)])
    await _add_tokens(user, 1)

    async with AsyncSessionLocal() as db:
        from zoneinfo import ZoneInfo
        now_hour = datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Tashkent")).hour
        p = await db.get(NotificationPolicy, scratch_policy)
        p.quiet_hours_start = now_hour
        p.quiet_hours_end = (now_hour + 1) % 24
        p.quiet_hours_respect = True
        await db.commit()

    async with AsyncSessionLocal() as db:
        result = await send_to_user(
            db, user_id=user, event_type=scratch_policy,
            title="t", body="b",
            skip_quiet_hours=True,
        )

    assert result == {"skipped": False, "sent": 1, "failed": 0, "revoked": 0}

async def test_in_quiet_hours_wrap_logic():
    from app.domains.notifications.policy import in_quiet_hours as _in_quiet_hours

    # 22→7 wrap window
    assert _in_quiet_hours(23, 22, 7) is True
    assert _in_quiet_hours(3, 22, 7) is True
    assert _in_quiet_hours(7, 22, 7) is False
    assert _in_quiet_hours(10, 22, 7) is False
    # Non-wrap window
    assert _in_quiet_hours(13, 12, 18) is True
    assert _in_quiet_hours(18, 12, 18) is False
    assert _in_quiet_hours(11, 12, 18) is False

async def test_unknown_event_type_uses_defaults(user, firebase_stub):
    """No policy row → deliver with defaults (enabled True, normal priority)."""
    from app.domains.notifications.service import send_to_user

    firebase_stub.set_responses([_StubResp(True)])
    await _add_tokens(user, 1)

    async with AsyncSessionLocal() as db:
        result = await send_to_user(
            db, user_id=user, event_type="totally.unknown.event",
            title="t", body="b",
        )
    assert result["sent"] == 1
    msg = firebase_stub.captured
    assert msg.android.priority == "normal"
    assert msg.apns.headers["apns-priority"] == "5"

# ---------------------------------------------------------------------------
# Per-user notification prefs (projects-r7p)
# ---------------------------------------------------------------------------

@pytest.fixture
async def user_prefs_cleanup(user):
    from app.domains.notifications.models import UserNotificationPrefs
    yield user
    async with AsyncSessionLocal() as db:
        await db.execute(delete(UserNotificationPrefs).where(UserNotificationPrefs.user_id == user))
        await db.commit()

async def test_user_mute_short_circuits_send(user_prefs_cleanup, scratch_policy, firebase_stub):
    """muted_events contains event_type → skip with user_muted, no FCM, no delay."""
    from app.domains.notifications.service import send_to_user
    from app.domains.notifications.models import UserNotificationPrefs

    firebase_stub.set_responses([_StubResp(True)])
    await _add_tokens(user_prefs_cleanup, 1)

    async with AsyncSessionLocal() as db:
        db.add(UserNotificationPrefs(
            user_id=user_prefs_cleanup,
            muted_events=[scratch_policy],
        ))
        await db.commit()

    async with AsyncSessionLocal() as db:
        result = await send_to_user(
            db, user_id=user_prefs_cleanup, event_type=scratch_policy,
            title="t", body="b",
        )
    assert result == {"skipped": True, "reason": "user_muted"}
    assert firebase_stub.captured is None

async def test_user_quiet_hours_delays_even_without_policy_window(
    user_prefs_cleanup, scratch_policy, firebase_stub, monkeypatch,
):
    """User-set quiet window alone triggers delay, even if policy has no window."""
    from app.domains.notifications import service as push_svc
    from app.celery.tasks import push as push_task_mod
    from app.domains.notifications.models import UserNotificationPrefs
    from zoneinfo import ZoneInfo

    firebase_stub.set_responses([_StubResp(True)])
    await _add_tokens(user_prefs_cleanup, 1)

    async with AsyncSessionLocal() as db:
        now_hour = datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Tashkent")).hour
        db.add(UserNotificationPrefs(
            user_id=user_prefs_cleanup,
            quiet_start=now_hour,
            quiet_end=(now_hour + 1) % 24,
            muted_events=[],
        ))
        # Ensure policy has no own quiet window
        p = await db.get(NotificationPolicy, scratch_policy)
        p.quiet_hours_start = None
        p.quiet_hours_end = None
        await db.commit()

    calls = []
    monkeypatch.setattr(
        push_task_mod.send_push_task, "apply_async",
        lambda **kw: calls.append(kw),
    )

    async with AsyncSessionLocal() as db:
        result = await push_svc.send_to_user(
            db, user_id=user_prefs_cleanup, event_type=scratch_policy,
            title="t", body="b",
        )
    assert result["skipped"] is True
    assert result["reason"] == "quiet_hours"
    assert result["delayed_seconds"] > 0
    assert len(calls) == 1
    assert firebase_stub.captured is None

async def test_both_quiet_windows_take_later_end(
    user_prefs_cleanup, scratch_policy, firebase_stub, monkeypatch,
):
    """Policy + user both in quiet → delay picks the LATER of the two ends."""
    from app.domains.notifications import service as push_svc
    from app.celery.tasks import push as push_task_mod
    from app.domains.notifications.models import UserNotificationPrefs
    from zoneinfo import ZoneInfo

    firebase_stub.set_responses([_StubResp(True)])
    await _add_tokens(user_prefs_cleanup, 1)

    async with AsyncSessionLocal() as db:
        now_hour = datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Tashkent")).hour
        # Policy window ends sooner; user window ends later — we must wait for later.
        policy_end = (now_hour + 1) % 24
        user_end = (now_hour + 3) % 24
        p = await db.get(NotificationPolicy, scratch_policy)
        p.quiet_hours_start = now_hour
        p.quiet_hours_end = policy_end
        p.quiet_hours_respect = True
        db.add(UserNotificationPrefs(
            user_id=user_prefs_cleanup,
            quiet_start=now_hour,
            quiet_end=user_end,
            muted_events=[],
        ))
        await db.commit()

    calls = []
    monkeypatch.setattr(
        push_task_mod.send_push_task, "apply_async",
        lambda **kw: calls.append(kw),
    )

    async with AsyncSessionLocal() as db:
        result = await push_svc.send_to_user(
            db, user_id=user_prefs_cleanup, event_type=scratch_policy,
            title="t", body="b",
        )
    assert result["reason"] == "quiet_hours"
    # Later end wins — delay must exceed 1h (policy's end) minus now-in-hour margin.
    # Conservative assertion: delay is at least ~2h (difference between the two ends).
    assert result["delayed_seconds"] >= 2 * 3600 - 60


# ---------------------------------------------------------------------------
# task.assigned policy must push for every push priority (projects-29d).
# ---------------------------------------------------------------------------


async def test_task_assigned_policy_seeded_enabled():
    """Migration seeds 'task.assigned' enabled — required for assignment FCM."""
    async with AsyncSessionLocal() as db:
        p = await db.get(NotificationPolicy, "task.assigned")
    assert p is not None, "task.assigned policy missing — migration not applied"
    assert p.enabled is True


@pytest.mark.parametrize(
    "policy_priority,expected_android,expected_apns",
    [
        (PushPriority.HIGH, "high", "10"),
        (PushPriority.NORMAL, "normal", "5"),
        (PushPriority.LOW, "normal", "5"),  # FCM has no LOW; mapped to normal.
    ],
)
async def test_task_assigned_pushes_at_all_priorities(
    user, scratch_policy, firebase_stub,
    policy_priority, expected_android, expected_apns,
):
    """task.assigned must reach FCM for HIGH, NORMAL, and LOW push priorities."""
    from app.domains.notifications.service import send_to_user

    firebase_stub.set_responses([_StubResp(True)])
    await _add_tokens(user, 1)

    async with AsyncSessionLocal() as db:
        p = await db.get(NotificationPolicy, scratch_policy)
        p.priority = policy_priority
        await db.commit()

    async with AsyncSessionLocal() as db:
        result = await send_to_user(
            db, user_id=user, event_type=scratch_policy,
            title="t", body="b",
        )
    assert result == {"skipped": False, "sent": 1, "failed": 0, "revoked": 0}
    msg = firebase_stub.captured
    assert msg is not None
    assert msg.android.priority == expected_android
    assert msg.apns.headers["apns-priority"] == expected_apns
