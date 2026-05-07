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
 *  - Receives: { type: "SET_AUTH_TOKEN", token: "<bearer>" }
 *  - Receives: { type: "TRIGGER_UPLOAD" }   (after new chunk is enqueued)
 *  - Sends:    { type: "UPLOAD_PROGRESS", chunkId, sessionId, sequence }
 *  - Sends:    { type: "UPLOAD_ERROR", chunkId, sessionId, error }
 */

"use strict";

// ─── IndexedDB constants (must match audioChunkQueue.ts) ──────────────────────

const DB_NAME = "audio_chunk_queue";
const DB_VERSION = 1;
const STORE = "chunks";

// ─── Upload state ─────────────────────────────────────────────────────────────

let authToken = null;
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
  const { type, token } = event.data || {};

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
 */
async function runUploadPass() {
  if (!authToken) return;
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
    // Auth failure — stop uploading, wait for new token from main thread
    authToken = null;
    await setStatus(record.chunk_id, "pending");
    notifyError(record, `Auth error ${response.status}`);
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
