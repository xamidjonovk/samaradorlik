/**
 * audioChunkQueueAdapter — unified queue API for browser and Tauri desktop.
 *
 * When running inside Tauri (isTauri() === true), delegates to
 * audioChunkQueueTauri which uses SQLite via Tauri commands. Chunks survive
 * full OS restarts — pending items resume automatically on next app launch.
 *
 * When running in a regular browser, delegates to audioChunkQueue (IndexedDB).
 * The browser path is unchanged from Phase 1.
 *
 * All callers should import from this module instead of importing
 * audioChunkQueue or audioChunkQueueTauri directly.
 */

import { isTauri } from "@/lib/tauriEnv";
import type { AudioChunkRecord, ChunkStatus } from "@/lib/audioChunkQueue";

// Lazy-load the correct backend at call time.
// This avoids importing Tauri-specific code paths in the browser bundle.

async function backend() {
  if (isTauri()) {
    return import("@/lib/audioChunkQueueTauri");
  }
  return import("@/lib/audioChunkQueue");
}

export async function enqueue(
  sessionId: string,
  sequence: number,
  blob: Blob
): Promise<AudioChunkRecord> {
  return (await backend()).enqueue(sessionId, sequence, blob);
}

export async function markAcked(chunkId: string): Promise<void> {
  return (await backend()).markAcked(chunkId);
}

export async function updateStatus(
  chunkId: string,
  status: ChunkStatus,
  bumpRetry = false
): Promise<void> {
  return (await backend()).updateStatus(chunkId, status, bumpRetry);
}

export async function getPending(): Promise<AudioChunkRecord[]> {
  return (await backend()).getPending();
}

export async function getBySession(
  sessionId: string
): Promise<AudioChunkRecord[]> {
  return (await backend()).getBySession(sessionId);
}

export async function clearSession(sessionId: string): Promise<void> {
  return (await backend()).clearSession(sessionId);
}

export async function getAll(): Promise<AudioChunkRecord[]> {
  return (await backend()).getAll();
}

// Re-export shared types so callers don't need two import lines
export type { AudioChunkRecord, ChunkStatus } from "@/lib/audioChunkQueue";
