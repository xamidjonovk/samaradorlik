---
title: Audio System — Recorder Hardening
tags:
  - audio
  - frontend
  - tauri
  - reliability
  - bugfix
date: 2026-05-08
status: shipped
---

# Recorder Hardening (2026-05-08)

Two front-end deliveries that stabilise long sessions and make audio-source intent explicit per session.

Pair with [[Audio System — Phase 2 Status]], [[Audio System — Phase 2 Tauri]], [[Audio System — Docker Services]].

## 1. Per-session audio source toggle (commit `ac91f3e`)

Replaced the single hardcoded `micOnly` prop with two independent UI checkboxes.

| Old | New |
|---|---|
| `<AudioRecorder micOnly />` | `<AudioRecorder defaultCaptureMic defaultCaptureSystem={false} />` |
| Mic always on | Mic toggle (default on) |
| System audio fixed at component mount | System-audio toggle (default off) |
| No validation | "Start" disabled when both off; runtime error if user cancels system-audio picker on system-only sessions |
| Hint text static | Hint adapts to Tauri vs browser and current toggle combo |

Files: `frontend/src/components/AudioRecorder.tsx`, `frontend/src/hooks/use-audio-recorder.ts`, `frontend/src/app/(app)/meetings/page.tsx`.

> [!note] Why per-session
> Some hokimiyat meetings happen in person (mic-only); others are over screen-share (system audio). Session intent is now explicit at start and visible in the panel.

## 2. Recorder lifecycle singleton + cookie auth (commit `6ba93f9`)

### Problem

- React component owned the `MediaRecorder`. SPA route changes unmounted the component and silently killed in-flight recording sessions.
- `<audio>` / `<video>` tags streaming session playback could not send `Authorization` headers, so authenticated `stream_session_audio` rejected them.
- A browser tab close mid-recording lost the trailing buffered chunks with no warning.

### Fix

**Module singleton** — `frontend/src/lib/audioRecorderStore.ts`

- Hoists `MediaRecorder`, mic/display streams, `AudioContext`, sequence counter, and pending-chunk promise out of React.
- Public surface: `subscribe`, `getSnapshot`, `start({captureMic, captureSystem, sessionId})`, `stop`, `pause`, `resume`, `isActive()`.
- Hook (`use-audio-recorder.ts`) is now a thin `useSyncExternalStore` subscriber that re-binds the latest `onChunk` closure each render but never owns the recorder.
- `AudioRecorder` rehydrates from the singleton on mount: if `audioRecorder.getSnapshot().sessionId` exists, the panel re-attaches to the live session and shows controls.

**Cookie-aware auth dep** — `backend/app/domains/auth/deps.py`

```python
async def get_current_user_media(
    request: Request,
    authorization: str | None = Header(None),
    access_token: str | None = Cookie(None),
):
    """Auth for media tags. Header path stays primary; cookie used by
    <audio>/<video>/<img> which cannot set Authorization."""
```

Wired into `stream_session_audio` in `backend/app/domains/audio/api.py`. Regular API endpoints continue to use the header-only `get_current_user`.

**`beforeunload` warning** — `frontend/src/app/(app)/layout.tsx`

```ts
useEffect(() => {
  const handler = (e: BeforeUnloadEvent) => {
    if (!audioRecorder.isActive()) return;
    e.preventDefault();
    e.returnValue = "";
  };
  window.addEventListener("beforeunload", handler);
  return () => window.removeEventListener("beforeunload", handler);
}, []);
```

Only fires on hard reload / tab close — SPA navigation is unaffected.

### UX additions

- Post-stop dead state shows "Sessiya yakunlandi" with a "Yangi sessiya" button.
- Panel shows the live `sessionId` and chunk count from the singleton, surviving any number of route changes.

## Verification

```bash
# 1. Start a session, navigate /meetings → /tasks → /meetings.
#    Panel rehydrates, recording continues, chunk sequence keeps rising.

# 2. Hard-reload the tab while recording.
#    Browser confirms before leaving; cancelling keeps the session alive.

# 3. Open the meeting playback page.
#    <audio> tag uses cookie auth, no 401.
docker exec hokimiyat_api curl -s -I \
  "http://localhost:8000/api/audio/sessions/<id>/stream" \
  -H "Cookie: access_token=<jwt>"
# expect: 200 OK
```

## Related

- [[Audio System — Phase 2 Tauri]] — desktop shell + tray
- [[Audio System — Phase 2 SQLite Queue]] — crash-resume queue
- [[Audio System — Docker Services]] — services + env reference
