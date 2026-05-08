---
title: Audio System — Phase 2 SQLite Queue
tags:
  - audio
  - tauri
  - sqlite
  - phase-2
  - desktop
date: 2026-05-08
status: shipped
---

# Audio System — Phase 2 SQLite Queue (projects-t8ve)

> [!abstract] Goal
> Replace the IndexedDB chunk queue with SQLite via a direct `sqlx` connection when running inside Tauri. The browser path is unchanged. Chunks now survive a full OS restart — pending items resume automatically on next app launch.

Related: [[Audio System — Phase 2 Tauri]] · [[Audio System — Plan]] · [[Audio System — Phase 2 Status]] · [[Audio System — Tasks]]

---

## BD Task

`projects-t8ve` — SQLite local queue inside Tauri (replace IndexedDB)

---

## File Layout

```
src-tauri/
└── src/
    ├── lib.rs          ← patched: init QueueDb, register 4 new commands
    └── queue.rs        ← NEW: SQLite pool init + 4 Tauri commands

frontend/src/
├── lib/
│   ├── tauriEnv.ts              ← patched: tauriInvoke() helper added
│   ├── audioChunkQueue.ts       ← unchanged (IndexedDB, browser path)
│   ├── audioChunkQueueTauri.ts  ← NEW: SQLite adapter (same API surface)
│   ├── audioChunkQueueAdapter.ts← NEW: isTauri() router (lazy imports)
│   └── audioUploadTauri.ts      ← NEW: main-thread upload loop for Tauri
└── hooks/
    ├── use-audio-chunk-queue.ts ← patched: import from adapter
    └── use-audio-upload-sw.ts   ← patched: Tauri path + SW path unified
components/
└── AudioRecorder.tsx            ← patched: drain uses adapter + Tauri trigger
```

---

## SQLite Schema

Mirrors the IndexedDB schema exactly so the two backends are interchangeable:

```sql
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id    TEXT    PRIMARY KEY,       -- UUID
    session_id  TEXT    NOT NULL,          -- recording session UUID
    sequence    INTEGER NOT NULL,          -- monotonically increasing per session
    status      TEXT    NOT NULL DEFAULT 'pending',  -- pending | uploading | acked
    retry_count INTEGER NOT NULL DEFAULT 0,
    checksum    TEXT    NOT NULL,          -- SHA-256 hex of blob bytes
    blob        BLOB    NOT NULL,          -- raw Opus/WebM bytes
    created_at  INTEGER NOT NULL           -- Unix ms timestamp
);
CREATE INDEX IF NOT EXISTS idx_status      ON chunks (status);
CREATE INDEX IF NOT EXISTS idx_session     ON chunks (session_id);
CREATE INDEX IF NOT EXISTS idx_sess_status ON chunks (session_id, status);
```

> [!note] Acked chunks are deleted, not updated
> `markAcked` → `DELETE FROM chunks WHERE chunk_id = ?`. The queue is a write-once, delete-on-ack store. No `acked` rows accumulate.

---

## Rust Command Surface

Defined in `src-tauri/src/queue.rs`, registered in `lib.rs`:

| Command | Args | Return | Purpose |
|---|---|---|---|
| `enqueue_chunk` | `chunk_id, session_id, sequence, checksum, blob_b64, created_at` | `()` | INSERT OR IGNORE new chunk |
| `get_pending_chunks` | — | `Vec<ChunkRecord>` | SELECT WHERE status='pending' ORDER BY created_at ASC |
| `ack_chunk` | `chunk_id` | `()` | DELETE chunk after server ACK |
| `update_chunk_status` | `chunk_id, status, bump_retry` | `()` | UPDATE status + optional retry_count++ |

> [!info] Blob transfer
> Raw bytes cross the IPC boundary as standard base64 strings. The JS side encodes before `enqueue_chunk` and decodes after `get_pending_chunks`. A minimal base64 encoder/decoder is inlined in `queue.rs` — no extra Rust dep.

---

## JS Adapter Pattern

`audioChunkQueueAdapter.ts` lazy-imports the correct backend at call time:

```ts
async function backend() {
  if (isTauri()) {
    return import("@/lib/audioChunkQueueTauri");  // SQLite via Tauri commands
  }
  return import("@/lib/audioChunkQueue");           // IndexedDB (unchanged)
}
```

All callers (`use-audio-chunk-queue.ts`, `use-audio-upload-sw.ts`, `AudioRecorder.tsx`) import from the adapter. The IndexedDB module is never loaded in Tauri; the Tauri module is never loaded in the browser.

---

## Key Decisions

> [!success] Upload runs in main thread inside Tauri, not the Service Worker
> The Service Worker runs in a separate worker context that does not have access to `window.__TAURI_INTERNALS__`. It cannot call Tauri commands. Therefore the SW upload path is **disabled** inside Tauri and replaced by `audioUploadTauri.ts` — a polling loop that runs in the main thread. The SW is still registered in browser mode; `use-audio-upload-sw.ts` branches on `isTauri()` to pick the right path.

> [!success] No @tauri-apps/api package required
> Tauri v2 exposes `window.__TAURI_INTERNALS__.invoke(cmd, args)` directly in the WebView. `tauriEnv.ts` now exports `tauriInvoke<T>(cmd, args)` which wraps this call. No npm package needed — avoids a network dependency and keeps the bundle smaller.

> [!success] Unencrypted SQLite in app-config-dir
> DB is stored at `<app-config-dir>/audio_chunk_queue.db` (e.g. `~/.config/hokimiyat-desktop/audio_chunk_queue.db` on Linux). No encryption — audio chunks are short-lived ephemeral data, not secrets. The OS user-data directory already has appropriate filesystem permissions.

> [!success] Direct sqlx pool — no tauri-plugin-sql
> `tauri-plugin-sql` was added then removed. Its `DbPool::execute/select` methods are `pub(crate)` so custom commands can't share the pool. Instead, `queue.rs` opens its own `SqlitePool` managed as `QueueDb` Tauri state. Simpler and dependency-light.

> [!success] No migration required
> No desktop users exist yet (Phase 2 is pre-release). If existing data needed to carry over from IndexedDB, an export → import step would be needed — deferred indefinitely.

> [!warning] INSERT OR IGNORE is idempotent
> If the app crashes after `enqueue_chunk` returns but before the UI updates, a retry will silently succeed without duplicating the row. This matches the IndexedDB `put()` idempotency from Phase 1.

---

## Crash-Resume Guarantee

1. `startTauriUploader()` is called on component mount (`use-audio-upload-sw.ts` effect).
2. First thing it does: fetch all `status = 'pending'` rows from SQLite.
3. If any are found (leftover from a crashed session), they are uploaded immediately before new recording begins.
4. The upload loop also polls every 5 seconds while the app is open, catching any chunks that fail mid-flight and get reset to `pending`.

**Test procedure (manual, Linux):**

```bash
# 1. Start Tauri app in dev mode
pnpm desktop:dev

# 2. Begin a recording session, let 3–4 chunks enqueue

# 3. Kill the app hard (simulates crash)
kill -9 $(pgrep hokimiyat-desktop)

# 4. Confirm DB has pending rows
sqlite3 ~/.config/hokimiyat-desktop/audio_chunk_queue.db \
  "SELECT chunk_id, status, sequence FROM chunks;"

# 5. Relaunch
pnpm desktop:dev

# 6. Observe: upload loop drains pending rows on startup
#    (check network tab or backend logs for POST /api/audio/chunk)
```

> [!tip] Expected result
> Pending rows disappear from SQLite within seconds of relaunch. Backend receives all chunks in sequence order.

---

## Upload Loop Behaviour (`audioUploadTauri.ts`)

| Parameter | Value | Notes |
|---|---|---|
| Poll interval | 5 000 ms | Background poll while app is open |
| Retry back-off | 2 000 ms | Gap before next chunk after a failed upload |
| Parallelism | sequential | Chunks uploaded one at a time to preserve order |
| Auth | `access_token` cookie | Same as SW path |
| Trigger | `triggerTauriUpload()` | Called immediately after `enqueue_chunk` |

---

## Browser Path Unchanged

`audioChunkQueue.ts` (IndexedDB) and `audioUploadSW.ts` / `audio-upload-sw.js` are untouched. The Service Worker still handles all browser uploads. The adapter ensures browser callers never load the Tauri module.

> [!warning] Service Worker still registered in browser mode
> `startTauriUploader()` / `registerAudioUploadSW()` are in the same `useEffect` in `use-audio-upload-sw.ts`, guarded by `isTauri()`. Only one path runs per session.
