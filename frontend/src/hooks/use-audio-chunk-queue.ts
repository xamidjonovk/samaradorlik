/**
 * useAudioChunkQueue — React hook wrapping the IndexedDB chunk queue.
 *
 * Provides reactive access to pending chunk counts and exposes all queue
 * operations. Intended for use by the uploader / recorder components.
 *
 * Usage:
 *   const { pendingCount, enqueueChunk, markAcked, clearSession } =
 *     useAudioChunkQueue(sessionId);
 */

"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  enqueue,
  markAcked,
  updateStatus,
  getPending,
  getBySession,
  clearSession,
  type AudioChunkRecord,
  type ChunkStatus,
} from "@/lib/audioChunkQueueAdapter";

interface UseAudioChunkQueueResult {
  /** Number of chunks in "pending" state across all sessions. */
  pendingCount: number;
  /** Enqueue a new blob for the active session. Returns the stored record. */
  enqueueChunk: (sequence: number, blob: Blob) => Promise<AudioChunkRecord>;
  /** Mark a chunk as acked (deletes it from IndexedDB). */
  ackChunk: (chunkId: string) => Promise<void>;
  /** Update a chunk's status explicitly (e.g., pending → uploading). */
  setChunkStatus: (
    chunkId: string,
    status: ChunkStatus,
    bumpRetry?: boolean
  ) => Promise<void>;
  /** All pending chunks (for reconnect / retry logic). */
  flushPending: () => Promise<AudioChunkRecord[]>;
  /** All chunks for the current session ordered by sequence. */
  getSessionChunks: () => Promise<AudioChunkRecord[]>;
  /** Delete every chunk for the current session. */
  clearCurrentSession: () => Promise<void>;
  /** Manually refresh the pendingCount (called automatically on mount). */
  refresh: () => Promise<void>;
}

export function useAudioChunkQueue(
  sessionId: string
): UseAudioChunkQueueResult {
  const [pendingCount, setPendingCount] = useState(0);
  // Prevent state updates after unmount
  const mounted = useRef(true);

  const refresh = useCallback(async () => {
    const pending = await getPending();
    if (mounted.current) {
      setPendingCount(pending.length);
    }
  }, []);

  useEffect(() => {
    mounted.current = true;
    refresh();
    return () => {
      mounted.current = false;
    };
  }, [refresh]);

  const enqueueChunk = useCallback(
    async (sequence: number, blob: Blob): Promise<AudioChunkRecord> => {
      const record = await enqueue(sessionId, sequence, blob);
      await refresh();
      return record;
    },
    [sessionId, refresh]
  );

  const ackChunk = useCallback(
    async (chunkId: string): Promise<void> => {
      await markAcked(chunkId);
      await refresh();
    },
    [refresh]
  );

  const setChunkStatus = useCallback(
    async (
      chunkId: string,
      status: ChunkStatus,
      bumpRetry = false
    ): Promise<void> => {
      await updateStatus(chunkId, status, bumpRetry);
      await refresh();
    },
    [refresh]
  );

  const flushPending = useCallback((): Promise<AudioChunkRecord[]> => {
    return getPending();
  }, []);

  const getSessionChunks = useCallback((): Promise<AudioChunkRecord[]> => {
    return getBySession(sessionId);
  }, [sessionId]);

  const clearCurrentSession = useCallback(async (): Promise<void> => {
    await clearSession(sessionId);
    await refresh();
  }, [sessionId, refresh]);

  return {
    pendingCount,
    enqueueChunk,
    ackChunk,
    setChunkStatus,
    flushPending,
    getSessionChunks,
    clearCurrentSession,
    refresh,
  };
}
