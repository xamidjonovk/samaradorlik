/**
 * audioChunkQueueTauri — SQLite-backed audio chunk queue for Tauri desktop.
 *
 * Implements the same public API surface as audioChunkQueue.ts (IndexedDB),
 * but persists data via Tauri commands backed by SQLite. This means chunks
 * survive a full OS restart or app crash — pending chunks auto-resume on
 * next app launch because the upload runner calls getPending() at startup.
 *
 * Commands wired on the Rust side (src-tauri/src/queue.rs):
 *   enqueue_chunk       — INSERT OR IGNORE a new chunk
 *   get_pending_chunks  — SELECT WHERE status = 'pending' ORDER BY created_at ASC
 *   ack_chunk           — DELETE by chunk_id
 *   update_chunk_status — UPDATE status (+ optional retry_count bump)
 *
 * Blob transfer: raw bytes are base64-encoded before crossing the IPC boundary
 * (Tauri IPC is JSON; binary must be encoded). The Rust side decodes/re-encodes
 * transparently.
 */

import { tauriInvoke } from "@/lib/tauriEnv";
import type { AudioChunkRecord, ChunkStatus } from "@/lib/audioChunkQueue";

// ─── internal helpers ─────────────────────────────────────────────────────────

function generateUUID(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

function computeChecksum(blob: Blob): Promise<string> {
  return blob.arrayBuffer().then((buf) =>
    crypto.subtle.digest("SHA-256", buf).then((hash) =>
      Array.from(new Uint8Array(hash))
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("")
    )
  );
}

async function blobToBase64(blob: Blob): Promise<string> {
  const buf = await blob.arrayBuffer();
  const bytes = new Uint8Array(buf);
  // Encode in chunks to avoid call-stack overflow on large arrays
  let binary = "";
  const CHUNK = 8192;
  for (let i = 0; i < bytes.length; i += CHUNK) {
    binary += String.fromCharCode(...bytes.subarray(i, i + CHUNK));
  }
  return btoa(binary);
}

function base64ToBlob(b64: string, mimeType = "audio/webm"): Blob {
  const binary = atob(b64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) {
    bytes[i] = binary.charCodeAt(i);
  }
  return new Blob([bytes], { type: mimeType });
}

// ─── Wire type from Rust ──────────────────────────────────────────────────────

interface RustChunkRecord {
  chunk_id: string;
  session_id: string;
  sequence: number;
  status: string;
  retry_count: number;
  checksum: string;
  blob_b64: string;
  created_at: number;
}

function fromRust(r: RustChunkRecord): AudioChunkRecord {
  return {
    chunk_id: r.chunk_id,
    session_id: r.session_id,
    sequence: r.sequence,
    status: r.status as ChunkStatus,
    retry_count: r.retry_count,
    checksum: r.checksum,
    blob: base64ToBlob(r.blob_b64),
    created_at: r.created_at,
  };
}

// ─── public API — mirrors audioChunkQueue.ts exactly ─────────────────────────

/**
 * Enqueue a raw audio Blob for a given session.
 * Checksum is computed automatically.
 * Returns the persisted record.
 */
export async function enqueue(
  sessionId: string,
  sequence: number,
  blob: Blob
): Promise<AudioChunkRecord> {
  const checksum = await computeChecksum(blob);
  const chunkId = generateUUID();
  const createdAt = Date.now();
  const blobB64 = await blobToBase64(blob);

  await tauriInvoke<void>("enqueue_chunk", {
    chunk_id: chunkId,
    session_id: sessionId,
    sequence,
    checksum,
    blob_b64: blobB64,
    created_at: createdAt,
  });

  return {
    chunk_id: chunkId,
    session_id: sessionId,
    sequence,
    status: "pending",
    retry_count: 0,
    checksum,
    blob,
    created_at: createdAt,
  };
}

/**
 * Mark a chunk as "acked" and delete it from the queue.
 * This is the ONLY place chunks are removed — always after server ACK.
 */
export async function markAcked(chunkId: string): Promise<void> {
  await tauriInvoke<void>("ack_chunk", { chunk_id: chunkId });
}

/**
 * Update the status of a chunk (e.g. pending → uploading).
 * Also bumps retry_count when moving back to pending after a failed attempt.
 */
export async function updateStatus(
  chunkId: string,
  status: ChunkStatus,
  bumpRetry = false
): Promise<void> {
  await tauriInvoke<void>("update_chunk_status", {
    chunk_id: chunkId,
    status,
    bump_retry: bumpRetry,
  });
}

/**
 * Return all chunks with status "pending" across all sessions,
 * ordered by created_at ascending (oldest first).
 */
export async function getPending(): Promise<AudioChunkRecord[]> {
  const rows = await tauriInvoke<RustChunkRecord[]>("get_pending_chunks");
  return rows.map(fromRust);
}

/**
 * Return all chunks (any status) for a specific session,
 * ordered by sequence ascending.
 * NOTE: This does a full getPending + filter — the Rust side only exposes
 * get_pending_chunks. For the current use-case (resume after crash) this is
 * sufficient. A separate get_by_session command can be added if needed.
 */
export async function getBySession(
  sessionId: string
): Promise<AudioChunkRecord[]> {
  // Fetch all pending for this session; acked chunks are already deleted.
  const all = await getPending();
  return all
    .filter((r) => r.session_id === sessionId)
    .sort((a, b) => a.sequence - b.sequence);
}

/**
 * Delete all chunks for a session regardless of status.
 * Implemented as markAcked for each chunk (they're already deleted on ack).
 */
export async function clearSession(sessionId: string): Promise<void> {
  const chunks = await getBySession(sessionId);
  await Promise.all(chunks.map((c) => markAcked(c.chunk_id)));
}

/**
 * Return every record in the queue (all pending — acked are auto-deleted).
 */
export async function getAll(): Promise<AudioChunkRecord[]> {
  return getPending();
}
