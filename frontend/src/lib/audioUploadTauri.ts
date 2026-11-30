/**
 * audioUploadTauri — main-thread upload runner for Tauri desktop.
 *
 * Inside Tauri the Service Worker does not have access to
 * window.__TAURI_INTERNALS__, so it cannot ack chunks back to SQLite.
 * This module replaces the SW upload path entirely when isTauri() is true.
 *
 * Design:
 *  - A polling loop runs every POLL_INTERVAL_MS, fetching pending chunks
 *    from SQLite and uploading them to the backend.
 *  - On app start (and after every app restart) it automatically drains
 *    any leftover chunks — this is the crash-resume guarantee.
 *  - triggerUpload() triggers an immediate pass outside the polling interval,
 *    called right after a new chunk is enqueued.
 *  - Uploads are sequential per chunk (no parallel uploads) to preserve
 *    ordering and avoid hammering the backend on resume.
 *  - Auth token is passed at call time via the same cookie as the SW path.
 */

import Cookies from "js-cookie";
import {
  getPending,
  markAcked,
  updateStatus,
} from "@/lib/audioChunkQueueAdapter";
import { refreshAccessToken } from "@/lib/apiClient";

// How often to poll for pending chunks (ms)
const POLL_INTERVAL_MS = 5_000;

// Minimum gap between retries for a single chunk (ms)
const MIN_RETRY_GAP_MS = 2_000;

// ─── module state ─────────────────────────────────────────────────────────────

let pollTimer: ReturnType<typeof setTimeout> | null = null;
let running = false;
let triggerPending = false;

export type UploadProgressEvent = {
  type: "UPLOAD_PROGRESS";
  chunkId: string;
  sessionId: string;
  sequence: number;
};

export type UploadErrorEvent = {
  type: "UPLOAD_ERROR";
  chunkId: string;
  sessionId: string;
  error: string;
};

export type UploadEvent = UploadProgressEvent | UploadErrorEvent;

type UploadEventHandler = (event: UploadEvent) => void;
const handlers = new Set<UploadEventHandler>();

function chunkUploadUrl(sessionId: string): string {
  return `/api/v1/audio/sessions/${sessionId}/chunks`;
}

function buildChunkForm(chunk: Awaited<ReturnType<typeof getPending>>[number]): FormData {
  const form = new FormData();
  form.append("sequence", String(chunk.sequence));
  form.append("checksum", chunk.checksum);
  form.append("chunk", chunk.blob, `chunk-${chunk.sequence}.webm`);
  return form;
}

// ─── public API ───────────────────────────────────────────────────────────────

/**
 * Start the periodic upload loop. Safe to call multiple times.
 * Runs an immediate pass so any chunks persisted before the last crash
 * are picked up right away.
 */
export function startTauriUploader(): void {
  if (pollTimer !== null) return; // already running
  schedulePoll(0); // immediate first pass
}

/**
 * Stop the upload loop. Call on logout.
 */
export function stopTauriUploader(): void {
  if (pollTimer !== null) {
    clearTimeout(pollTimer);
    pollTimer = null;
  }
}

/**
 * Trigger an immediate upload pass outside the normal polling interval.
 * Call this right after enqueuing a new chunk (mirrors triggerSWUpload).
 */
export function triggerTauriUpload(): void {
  if (running) {
    triggerPending = true;
    return;
  }
  if (pollTimer !== null) {
    clearTimeout(pollTimer);
    pollTimer = null;
  }
  schedulePoll(0);
}

/**
 * Subscribe to upload progress and error events.
 * Returns an unsubscribe function.
 */
export function onTauriUploadEvent(handler: UploadEventHandler): () => void {
  handlers.add(handler);
  return () => handlers.delete(handler);
}

// ─── internal upload loop ─────────────────────────────────────────────────────

function schedulePoll(delayMs: number): void {
  pollTimer = setTimeout(async () => {
    pollTimer = null;
    await runUploadPass();
    // Re-schedule unless stopTauriUploader was called
    if (pollTimer === null) {
      schedulePoll(POLL_INTERVAL_MS);
    }
  }, delayMs);
}

async function runUploadPass(): Promise<void> {
  if (running) return;
  running = true;
  triggerPending = false;

  try {
    const pending = await getPending();
    for (const chunk of pending) {
      if (!running) break; // stopTauriUploader() was called mid-loop

      let token = Cookies.get("access_token");
      if (!token) {
        // No auth — skip upload but don't error; will retry next poll
        break;
      }

      try {
        await updateStatus(chunk.chunk_id, "uploading");

        const form = buildChunkForm(chunk);

        let res = await fetch(chunkUploadUrl(chunk.session_id), {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
          body: form,
        });

        // 401 — attempt single-flight token refresh then retry once.
        if (res.status === 401) {
          let freshToken: string;
          try {
            freshToken = await refreshAccessToken();
          } catch {
            // Hard refresh failure — apiClient already redirects to /login.
            await updateStatus(chunk.chunk_id, "pending", true).catch(() => {});
            break;
          }
          // Re-read the form body (FormData is consumed, must rebuild)
          const retryForm = buildChunkForm(chunk);
          res = await fetch(chunkUploadUrl(chunk.session_id), {
            method: "POST",
            headers: { Authorization: `Bearer ${freshToken}` },
            body: retryForm,
          });
          // Update token for remaining chunks in this pass
          token = freshToken;
        }

        if ([400, 404, 409, 410].includes(res.status)) {
          const detail = await res.text().catch(() => res.statusText);
          await markAcked(chunk.chunk_id);
          handlers.forEach((h) =>
            h({
              type: "UPLOAD_ERROR",
              chunkId: chunk.chunk_id,
              sessionId: chunk.session_id,
              error: `Permanent error ${res.status}: ${detail}`,
            })
          );
          continue;
        }

        if (res.status !== 201) {
          throw new Error(`HTTP ${res.status} ${res.statusText}`);
        }

        await markAcked(chunk.chunk_id);
        handlers.forEach((h) =>
          h({
            type: "UPLOAD_PROGRESS",
            chunkId: chunk.chunk_id,
            sessionId: chunk.session_id,
            sequence: chunk.sequence,
          })
        );
      } catch (err) {
        const errMsg = err instanceof Error ? err.message : String(err);
        // Reset to pending with a bumped retry count so the chunk is retried
        await updateStatus(chunk.chunk_id, "pending", true).catch(() => {});
        handlers.forEach((h) =>
          h({
            type: "UPLOAD_ERROR",
            chunkId: chunk.chunk_id,
            sessionId: chunk.session_id,
            error: errMsg,
          })
        );
        // Brief back-off before attempting the next chunk
        await delay(MIN_RETRY_GAP_MS);
      }
    }
  } finally {
    running = false;
    // If triggerUpload() was called while we were running, kick off another pass
    if (triggerPending) {
      triggerPending = false;
      schedulePoll(0);
    }
  }
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
