/**
 * useAudioUploadSW — React hook for audio chunk upload.
 *
 * In the browser  → registers the Service Worker and delegates to it.
 * Inside Tauri    → uses the main-thread Tauri uploader (audioUploadTauri).
 *                   The SW can't reach window.__TAURI_INTERNALS__, so SQLite
 *                   acks must happen in the main thread.
 *
 * Both paths expose the same interface:
 *   enqueueAndUpload(sessionId, sequence, blob) → persists + triggers upload
 *   lastError   — most recent upload error
 *   ackedCount  — chunks ACKed by the server since mount
 */

"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Cookies from "js-cookie";
import { isTauri } from "@/lib/tauriEnv";
import {
  registerAudioUploadSW,
  updateSWToken,
  triggerSWUpload,
  onSWEvent,
  type SWEvent,
} from "@/lib/audioUploadSW";
import {
  startTauriUploader,
  stopTauriUploader,
  triggerTauriUpload,
  onTauriUploadEvent,
  type UploadEvent,
} from "@/lib/audioUploadTauri";
import { enqueue } from "@/lib/audioChunkQueueAdapter";
import type { AudioChunkRecord } from "@/lib/audioChunkQueue";

interface UseAudioUploadSWResult {
  /**
   * Persist a chunk to the queue (SQLite in Tauri, IndexedDB in browser)
   * and immediately trigger an upload pass.
   */
  enqueueAndUpload: (
    sessionId: string,
    sequence: number,
    blob: Blob
  ) => Promise<AudioChunkRecord>;
  /** Most recent upload error message, or null. */
  lastError: string | null;
  /** Number of chunks ACKed by the server since mount. */
  ackedCount: number;
}

export function useAudioUploadSW(sessionId: string): UseAudioUploadSWResult {
  const [lastError, setLastError] = useState<string | null>(null);
  const [ackedCount, setAckedCount] = useState(0);
  const registered = useRef(false);

  // ─── Tauri path ─────────────────────────────────────────────────────────────
  useEffect(() => {
    if (!isTauri()) return;
    startTauriUploader();
    return () => stopTauriUploader();
  }, []);

  useEffect(() => {
    if (!isTauri()) return;
    const unsub = onTauriUploadEvent((event: UploadEvent) => {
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

  // ─── Browser SW path ────────────────────────────────────────────────────────
  useEffect(() => {
    if (isTauri()) return;
    if (registered.current) return;
    registered.current = true;

    const token = Cookies.get("access_token");
    if (!token) return;

    // Pass expiresAt from authStore so the SW knows when the token expires.
    // onTokenRefreshed() in audioUploadSW will keep it updated automatically
    // after every subsequent refresh — no polling needed.
    import("@/store/authStore").then(({ useAuthStore }) => {
      const expiresAt = useAuthStore.getState().accessExpiresAt ?? undefined;
      registerAudioUploadSW(token, expiresAt).catch((err) => {
        console.error("[useAudioUploadSW] SW registration error:", err);
      });
    });
  }, []);

  // Subscribe to SW events (browser only)
  useEffect(() => {
    if (isTauri()) return;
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

  // ─── Shared enqueue + trigger ─────────────────────────────────────────────
  const enqueueAndUpload = useCallback(
    async (
      sid: string,
      sequence: number,
      blob: Blob
    ): Promise<AudioChunkRecord> => {
      if (!sid) {
        throw new Error("enqueueAndUpload: sessionId is required");
      }
      // Adapter picks SQLite (Tauri) or IndexedDB (browser) automatically
      const record = await enqueue(sid, sequence, blob);

      if (isTauri()) {
        triggerTauriUpload();
      } else {
        triggerSWUpload();
      }

      return record;
    },
    []
  );

  return { enqueueAndUpload, lastError, ackedCount };
}
