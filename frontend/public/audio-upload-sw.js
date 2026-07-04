/**
 * audio-upload-sw.js — Service Worker background uploader with ACK protocol.
 *
 * Responsibilities:
 *  - Opens the same IndexedDB "audio_chunk_queue" store written by audioChunkQueue.ts
 *  - Periodically scans for pending chunks and uploads them in sequence order
 *  - POSTs each chunk (multipart/form-data) to POST /api/audio/sessions/{id}/chunks
 *  - Deletes the chunk from IndexedDB ONLY after receiving HTTP 201 (server ACK)
 *  - Uses exponential back-off on failure: 1s → 2s → 4s → … → max 30s
 *  - Handles network reconnect via "online" event triggered upload pass
 *  - Survives tab background throttling (SW is not throttled)
 *
 * Communication with main thread (postMessage):
 *  - Receives: { type: "SET_AUTH_TOKEN", token }         — legacy compat
 *  - Receives: { type: "auth/token", token, expiresAt }  — new token bridge (projects-lvco)
 *  - Receives: { type: "TRIGGER_UPLOAD" }                — after new chunk is enqueued
 *  - Sends:    { type: "UPLOAD_PROGRESS", chunkId, sessionId, sequence }
 *  - Sends:    { type: "UPLOAD_ERROR", chunkId, sessionId, error }
 *  - Sends:    { type: "auth/refresh-needed" }           — when chunk POST returns 401/403
 *
 * Token refresh contract (projects-lvco):
 *  On 401/403 response the SW:
 *    1. Clears authToken (stops further uploads).
 *    2. Marks the failing chunk as "pending_auth" in IndexedDB (NOT deleted).
 *    3. Posts { type: "auth/refresh-needed" } to main thread.
 *  When main thread sends a fresh { type: "auth/token" } message the SW:
 *    1. Stores the new token.
 *    2. Promotes all "pending_auth" chunks back to "pending".
 *    3. Schedules an immediate upload pass.
 */

"use strict";

// ─── IndexedDB constants (must match audioChunkQueue.ts) ──────────────────────

const DB_NAME = "audio_chunk_queue";
const DB_VERSION = 1;
const STORE = "chunks";

// ─── Upload state ─────────────────────────────────────────────────────────────

let authToken = null;
let authExpiresAt = 0;   // epoch ms; 0 means unknown
let isUploading = false;
let uploadScheduled = false;

// Per-chunk back-off tracking: chunkId → { delay, timer }
const backoff = new Map();

const BACKOFF_BASE_MS = 1000;
const BACKOFF_MAX_MS = 30000;

// ─── SW lifecycle ─────────────────────────────────────────────────────────────

self.addEventListener("install", () => {
  // Take control immediately — no need to wait for old SW to retire
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

// ─── Message handling from main thread ───────────────────────────────────────

self.addEventListener("message", (event) => {
  const { type, token, expiresAt } = event.data || {};

  // New token bridge message (projects-lvco)
  if (type === "auth/token") {
    authToken = token || null;
    authExpiresAt = expiresAt || 0;
    // Promote any chunks that were paused waiting for auth, then upload.
    resumePendingAuth().then(() => scheduleUpload(0));
    return;
  }

  // Legacy SET_AUTH_TOKEN kept for backward compat during rollout
  if (type === "SET_AUTH_TOKEN") {
    authToken = token || null;
    // Kick off an upload pass whenever a token arrives
    scheduleUpload(0);
    return;
  }

  if (type === "TRIGGER_UPLOAD") {
    scheduleUpload(0);
    return;
  }
});

// Resume uploads when the network comes back
self.addEventListener("online", () => {
  scheduleUpload(0);
});

// ─── Upload orchestration ─────────────────────────────────────────────────────

/**
 * Schedule an upload pass after `delayMs` milliseconds.
 * Debounced: if an upload is already running or scheduled, this is a no-op.
 */
function scheduleUpload(delayMs) {
  if (isUploading || uploadScheduled) return;
  uploadScheduled = true;
  setTimeout(() => {
    uploadScheduled = false;
    runUploadPass();
  }, delayMs);
}

// Cap on how long we'll keep polling for a token before giving up on a
// given pass. Individual retries are cheap (setTimeout), so this is just
// a safety valve, not a real deadline for the recording.
const NO_TOKEN_RETRY_MS = 1000;

/**
 * Process pending chunks one at a time, re-checking the queue between
 * batches so that chunks enqueued WHILE the pass was already running do
 * not have to wait for the next external trigger.
 *
 * Why the inner loop matters:
 * `scheduleUpload()` is a no-op while `isUploading === true`, so every
 * `TRIGGER_UPLOAD` arriving during an in-flight upload is silently
 * dropped. Without the loop below, chunks produced during a slow upload
 * would sit in IDB until the *next* MediaRecorder chunk's trigger fired
 * a fresh pass, accumulating into a multi-chunk burst that overloaded
 * nginx and timed out on the server side. Looping until the queue is
 * empty (or until every remaining chunk is in back-off) keeps the
 * upload rate matched to the chunk-production rate.
 *
 * Startup race with auth token (bug fix, 2026-07-03):
 * `enqueueAndUpload()` on the main thread calls `triggerSWUpload()`
 * (-> TRIGGER_UPLOAD -> scheduleUpload(0)) as soon as the first chunk is
 * enqueued, which can happen before the SW has received its first
 * "auth/token" postMessage (registerAudioUploadSW() races the recorder's
 * CHUNK_INTERVAL_MS timer). Previously `runUploadPass()` returned
 * immediately with no token and nothing was ever scheduled to retry —
 * `scheduleUpload()` is a no-op while `uploadScheduled` is false again,
 * so the chunk sat in IDB, invisible, until an unrelated later event
 * (the ~60s token-refresh broadcast) happened to call scheduleUpload().
 * For meetings shorter than that window, PATCH /end fired first and the
 * chunk arrived after the session had already left RECORDING, so the
 * server correctly (but uselessly) rejected it with 409 — session ends
 * up permanently ERROR("no chunks in MinIO...") despite the chunk having
 * been produced and queued the whole time. Fix: when no token is present
 * yet, keep polling on a short fixed interval instead of giving up.
 */
async function runUploadPass() {
  if (!authToken) {
    scheduleUpload(NO_TOKEN_RETRY_MS);
    return;
  }
  if (isUploading) return;

  isUploading = true;
  try {
    while (true) {
      const pending = await getPendingChunks();
      // Filter out chunks that are currently in exponential-backoff —
      // their setTimeout will re-trigger this pass when ready, so we
      // must not spin uploading a chunk that is meant to be waiting.
      const uploadable = pending.filter((chunk) => {
        const state = backoff.get(chunk.chunk_id);
        return !(state && state.waiting);
      });
      if (uploadable.length === 0) break;

      for (const chunk of uploadable) {
        await uploadChunk(chunk);
      }
      // Loop again — new chunks may have been enqueued during the
      // batch, and any back-off retries that expired mid-batch should
      // now be picked up.
    }
  } finally {
    isUploading = false;
  }
}

// ─── Single chunk upload ──────────────────────────────────────────────────────

async function uploadChunk(record) {
  // If this chunk is in back-off, skip it this pass
  const state = backoff.get(record.chunk_id);
  if (state && state.waiting) return;

  // Mark as uploading in IDB
  await setStatus(record.chunk_id, "uploading");

  const url = `/api/v1/audio/sessions/${record.session_id}/chunks`;

  const formData = new FormData();
  formData.append("sequence", String(record.sequence));
  if (record.checksum) {
    formData.append("checksum", record.checksum);
  }
  formData.append("chunk", record.blob, `chunk-${record.sequence}.webm`);

  let response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${authToken}`,
      },
      body: formData,
    });
  } catch (networkErr) {
    // Network failure — schedule retry with back-off
    handleRetry(record, String(networkErr));
    return;
  }

  if (response.status === 201) {
    // Server ACKed — remove from queue
    await deleteChunk(record.chunk_id);
    backoff.delete(record.chunk_id);
    notifyProgress(record);
    return;
  }

  if (response.status === 503 || response.status === 429) {
    // Transient server error — retry with back-off
    const errorText = await response.text().catch(() => `HTTP ${response.status}`);
    handleRetry(record, errorText);
    return;
  }

  if (
    response.status === 400 ||
    response.status === 404 ||
    response.status === 409 ||
    response.status === 410
  ) {
    // Permanent client errors — drop the chunk so we don't loop forever.
    //   400  bad request / checksum mismatch
    //   404  unknown session (e.g. server side reset)
    //   409  session already finalised — late chunk arrived after Stop
    //   410  session deleted
    const errorText = await response.text().catch(() => "Bad request");
    notifyError(record, `Permanent error ${response.status}: ${errorText}`);
    await deleteChunk(record.chunk_id);
    backoff.delete(record.chunk_id);
    return;
  }

  if (response.status === 401 || response.status === 403) {
    // Auth failure — pause this chunk in "pending_auth" (NOT deleted).
    // Signal main thread to refresh; upload resumes on the next auth/token message.
    authToken = null;
    authExpiresAt = 0;
    await setStatus(record.chunk_id, "pending_auth");
    notifyError(record, `Auth error ${response.status} — awaiting token refresh`);
    // Ask main thread for a fresh token via the single-flight refresh gate.
    broadcastToClients({ type: "auth/refresh-needed" });
    return;
  }

  // Any other 4xx/5xx — retry with back-off
  const errorText = await response.text().catch(() => `HTTP ${response.status}`);
  handleRetry(record, errorText);
}

// ─── Back-off logic ───────────────────────────────────────────────────────────

function handleRetry(record, errorReason) {
  const existing = backoff.get(record.chunk_id) || { delay: 0 };
  const nextDelay = existing.delay === 0
    ? BACKOFF_BASE_MS
    : Math.min(existing.delay * 2, BACKOFF_MAX_MS);

  backoff.set(record.chunk_id, { delay: nextDelay, waiting: true });
  notifyError(record, `${errorReason} — retrying in ${nextDelay}ms`);

  // Reset chunk status back to pending in IDB
  setStatus(record.chunk_id, "pending", true).catch(() => {});

  setTimeout(() => {
    const state = backoff.get(record.chunk_id);
    if (state) state.waiting = false;
    scheduleUpload(0);
  }, nextDelay);
}

// ─── Notifications to main thread ────────────────────────────────────────────

async function broadcastToClients(message) {
  const allClients = await self.clients.matchAll({ includeUncontrolled: true });
  for (const client of allClients) {
    client.postMessage(message);
  }
}

function notifyProgress(record) {
  broadcastToClients({
    type: "UPLOAD_PROGRESS",
    chunkId: record.chunk_id,
    sessionId: record.session_id,
    sequence: record.sequence,
  });
}

function notifyError(record, error) {
  broadcastToClients({
    type: "UPLOAD_ERROR",
    chunkId: record.chunk_id,
    sessionId: record.session_id,
    error,
  });
}

// ─── Auth token helpers ───────────────────────────────────────────────────────

/**
 * Promote all "pending_auth" chunks back to "pending" so the upload loop
 * picks them up with the newly-arrived token.
 */
async function resumePendingAuth() {
  const db = await openDB();
  try {
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      const store = tx.objectStore(STORE);
      const idx = store.index("by_status");
      const req = idx.openCursor(IDBKeyRange.only("pending_auth"));
      req.onsuccess = () => {
        const cursor = req.result;
        if (!cursor) return;
        const record = cursor.value;
        record.status = "pending";
        cursor.update(record);
        cursor.continue();
      };
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  } finally {
    db.close();
  }
}

// ─── IndexedDB helpers ────────────────────────────────────────────────────────

function openDB() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);

    req.onupgradeneeded = (event) => {
      const db = event.target.result;
      if (!db.objectStoreNames.contains(STORE)) {
        const store = db.createObjectStore(STORE, { keyPath: "chunk_id" });
        store.createIndex("by_session", "session_id", { unique: false });
        store.createIndex("by_status", "status", { unique: false });
        store.createIndex("by_session_status", ["session_id", "status"], { unique: false });
      }
    };

    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

async function getPendingChunks() {
  const db = await openDB();
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, "readonly");
      const idx = tx.objectStore(STORE).index("by_status");
      const req = idx.getAll(IDBKeyRange.only("pending"));
      req.onsuccess = () => {
        const records = req.result;
        // Sort by session, then by sequence to maintain ordering
        records.sort((a, b) => {
          if (a.session_id !== b.session_id) {
            return a.created_at - b.created_at;
          }
          return a.sequence - b.sequence;
        });
        resolve(records);
      };
      req.onerror = () => reject(req.error);
    });
  } finally {
    db.close();
  }
}

async function setStatus(chunkId, status, bumpRetry = false) {
  const db = await openDB();
  try {
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      const store = tx.objectStore(STORE);
      const getReq = store.get(chunkId);
      getReq.onsuccess = () => {
        const record = getReq.result;
        if (record) {
          record.status = status;
          if (bumpRetry) record.retry_count = (record.retry_count || 0) + 1;
          store.put(record);
        }
      };
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  } finally {
    db.close();
  }
}

async function deleteChunk(chunkId) {
  const db = await openDB();
  try {
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      tx.objectStore(STORE).delete(chunkId);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
  } finally {
    db.close();
  }
}
