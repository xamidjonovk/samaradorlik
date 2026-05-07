/**
 * useAudioUploadSW — React hook for the audio upload Service Worker.
 *
 * - Registers the SW on mount, passing the current auth token.
 * - Re-sends the token whenever cookies change (token refresh).
 * - Calls triggerSWUpload() after a chunk is enqueued.
 * - Exposes upload progress and error events to the UI.
 *
 * Usage:
 *   const { enqueueAndUpload, lastError } = useAudioUploadSW(sessionId);
 */

"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Cookies from "js-cookie";
import {
  registerAudioUploadSW,
  updateSWToken,
  triggerSWUpload,
  onSWEvent,
  type SWEvent,
} from "@/lib/audioUploadSW";
import { enqueue, type AudioChunkRecord } from "@/lib/audioChunkQueue";

interface UseAudioUploadSWResult {
  /**
   * Enqueue a chunk into IndexedDB and immediately signal the SW to upload.
   * `sessionId` is passed at call time so a freshly-issued server id reaches
   * IDB without waiting for a React re-render of the parent component.
   */
  enqueueAndUpload: (
    sessionId: string,
    sequence: number,
    blob: Blob
  ) => Promise<AudioChunkRecord>;
  /** Most recent SW error message, or null. */
  lastError: string | null;
  /** Number of chunks ACKed by the server since mount. */
  ackedCount: number;
}

export function useAudioUploadSW(sessionId: string): UseAudioUploadSWResult {
  const [lastError, setLastError] = useState<string | null>(null);
  const [ackedCount, setAckedCount] = useState(0);
  const registered = useRef(false);

  // Register SW and push the auth token on first mount
  useEffect(() => {
    if (registered.current) return;
    registered.current = true;

    const token = Cookies.get("access_token");
    if (!token) return;

    registerAudioUploadSW(token).catch((err) => {
      console.error("[useAudioUploadSW] SW registration error:", err);
    });
  }, []);

  // Re-send token when the cookie changes (covers token refresh)
  useEffect(() => {
    const interval = setInterval(() => {
      const token = Cookies.get("access_token");
      if (token) {
        updateSWToken(token).catch(() => {});
      }
    }, 60_000); // check every minute

    return () => clearInterval(interval);
  }, []);

  // Subscribe to SW events for this session
  useEffect(() => {
    const unsub = onSWEvent((event: SWEvent) => {
      if (event.sessionId !== sessionId) return;

      if (event.type === "UPLOAD_PROGRESS") {
        setAckedCount((c) => c + 1);
        setLastError(null);
      } else if (event.type === "UPLOAD_ERROR") {
        setLastError(event.error);
      }
    });

    return unsub;
  }, [sessionId]);

  const enqueueAndUpload = useCallback(
    async (
      sid: string,
      sequence: number,
      blob: Blob
    ): Promise<AudioChunkRecord> => {
      if (!sid) {
        throw new Error("enqueueAndUpload: sessionId is required");
      }
      const record = await enqueue(sid, sequence, blob);
      triggerSWUpload();
      return record;
    },
    []
  );

  return { enqueueAndUpload, lastError, ackedCount };
}
