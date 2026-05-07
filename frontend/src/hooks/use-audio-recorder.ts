/**
 * useAudioRecorder — React hook for browser audio capture.
 *
 * Captures system audio (getDisplayMedia) and microphone (getUserMedia),
 * merges them via AudioContext, and encodes to Opus/WebM chunks every
 * CHUNK_INTERVAL_MS milliseconds. Each chunk is fed to the IndexedDB queue
 * via the enqueueChunk callback supplied by useAudioChunkQueue.
 *
 * Permission errors and stream disconnects are handled gracefully:
 * - Permission denied → state becomes "error" with a descriptive message
 * - Stream ending unexpectedly → recording stops cleanly
 */

"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { AudioChunkRecord } from "@/lib/audioChunkQueue";

// How often (ms) the MediaRecorder fires ondataavailable
const CHUNK_INTERVAL_MS = 2_000;

// Preferred MIME type — falls back to audio/webm when Opus is not supported
const PREFERRED_MIME =
  typeof MediaRecorder !== "undefined" &&
  MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
    ? "audio/webm;codecs=opus"
    : "audio/webm";

export type RecorderState = "idle" | "recording" | "paused" | "error";

export interface UseAudioRecorderOptions {
  /** Called for every encoded chunk produced by MediaRecorder. */
  onChunk: (sequence: number, blob: Blob) => Promise<AudioChunkRecord>;
  /** Optional: called when recording stops (normally or on error). */
  onStop?: () => void;
  /**
   * If true, skip getDisplayMedia entirely and record only the microphone.
   * Useful for `/meetings` where we don't need system audio and want to
   * avoid the screen-picker prompt.
   */
  micOnly?: boolean;
}

export interface UseAudioRecorderResult {
  state: RecorderState;
  /** Human-readable error if state === "error" */
  errorMessage: string | null;
  /** Active session UUID (set when recording starts, cleared on stop). */
  sessionId: string | null;
  /** Total chunks produced this session. */
  chunkCount: number;
  /**
   * The merged MediaStream produced by the AudioContext destination while
   * recording. `null` when idle or stopped. Consumers can use this to drive
   * a live waveform / level meter (`AudioContext` + `AnalyserNode`).
   */
  stream: MediaStream | null;
  start: () => Promise<void>;
  stop: () => void;
  pause: () => void;
  resume: () => void;
}

function generateUUID(): string {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    return (c === "x" ? r : (r & 0x3) | 0x8).toString(16);
  });
}

export function useAudioRecorder(
  options: UseAudioRecorderOptions
): UseAudioRecorderResult {
  const { onChunk, onStop, micOnly = false } = options;

  const [state, setState] = useState<RecorderState>("idle");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [chunkCount, setChunkCount] = useState(0);
  const [stream, setStream] = useState<MediaStream | null>(null);

  // Mutable refs that must not trigger re-renders
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const displayStreamRef = useRef<MediaStream | null>(null);
  const micStreamRef = useRef<MediaStream | null>(null);
  const mergedStreamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const sequenceRef = useRef(0);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  // ─── cleanup helper ────────────────────────────────────────────────────────
  const cleanup = useCallback(() => {
    if (mediaRecorderRef.current) {
      try {
        if (mediaRecorderRef.current.state !== "inactive") {
          mediaRecorderRef.current.stop();
        }
      } catch (_) {
        // ignore
      }
      mediaRecorderRef.current = null;
    }

    [displayStreamRef, micStreamRef, mergedStreamRef].forEach((ref) => {
      ref.current?.getTracks().forEach((t) => t.stop());
      ref.current = null;
    });

    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
  }, []);

  // ─── stop (public) ─────────────────────────────────────────────────────────
  const stop = useCallback(() => {
    cleanup();
    if (mountedRef.current) {
      setState("idle");
      setSessionId(null);
      setStream(null);
      sequenceRef.current = 0;
    }
    onStop?.();
  }, [cleanup, onStop]);

  // ─── start ─────────────────────────────────────────────────────────────────
  const start = useCallback(async () => {
    // Guard: don't start if already running
    if (state === "recording" || state === "paused") return;

    setErrorMessage(null);

    // 1. Capture display audio (system audio).
    // Spec requires `video: true` for getDisplayMedia (audio-only is unsupported
    // in Chromium and rejected with NotSupportedError). We request video to satisfy
    // the API, then drop the video tracks immediately. If the user cancels the
    // picker, denies permission, or the browser doesn't support display capture
    // (Firefox/Safari), we fall back to mic-only recording so phase-1 demo works
    // everywhere.
    let displayStream: MediaStream | null = null;
    if (!micOnly && navigator.mediaDevices?.getDisplayMedia) {
      try {
        displayStream = await navigator.mediaDevices.getDisplayMedia({
          video: true,
          audio: true,
        });
        // Drop video tracks — we only want audio.
        displayStream.getVideoTracks().forEach((t) => t.stop());
      } catch (err) {
        // NotAllowedError (user cancelled) and NotSupportedError (no display
        // audio on this browser) both degrade to mic-only — log only.
        console.warn(
          "[AudioRecorder] System audio unavailable, falling back to mic-only:",
          (err as Error).message
        );
        displayStream = null;
      }
    }

    // 2. Capture microphone
    let micStream: MediaStream;
    try {
      micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      displayStream?.getTracks().forEach((t) => t.stop());
      const msg =
        err instanceof DOMException && err.name === "NotAllowedError"
          ? "Microphone permission denied."
          : `Could not access microphone: ${(err as Error).message}`;
      if (mountedRef.current) {
        setState("error");
        setErrorMessage(msg);
      }
      return;
    }

    // 3. Merge streams via AudioContext
    const audioCtx = new AudioContext();
    const destination = audioCtx.createMediaStreamDestination();

    const displayTracks = displayStream?.getAudioTracks() ?? [];
    if (displayTracks.length > 0) {
      audioCtx
        .createMediaStreamSource(new MediaStream(displayTracks))
        .connect(destination);
    }

    const micTracks = micStream.getAudioTracks();
    if (micTracks.length > 0) {
      audioCtx
        .createMediaStreamSource(new MediaStream(micTracks))
        .connect(destination);
    }

    const mergedStream = destination.stream;

    // Store refs
    displayStreamRef.current = displayStream;
    micStreamRef.current = micStream;
    mergedStreamRef.current = mergedStream;
    audioCtxRef.current = audioCtx;

    // 4. Set up MediaRecorder
    const newSessionId = generateUUID();
    sequenceRef.current = 0;

    const recorder = new MediaRecorder(mergedStream, {
      mimeType: PREFERRED_MIME,
    });
    mediaRecorderRef.current = recorder;

    recorder.ondataavailable = async (event) => {
      if (!event.data || event.data.size === 0) return;
      const seq = sequenceRef.current++;
      try {
        await onChunk(seq, event.data);
        if (mountedRef.current) {
          setChunkCount((c) => c + 1);
        }
      } catch (err) {
        console.error("[AudioRecorder] Failed to enqueue chunk:", err);
      }
    };

    recorder.onerror = () => {
      if (mountedRef.current) {
        setState("error");
        setErrorMessage("MediaRecorder error — recording stopped.");
      }
      cleanup();
      onStop?.();
    };

    // Handle stream ending (e.g. user stops screen share or unplugs mic)
    [displayStream, micStream].forEach((stream) => {
      stream?.getTracks().forEach((track) => {
        track.onended = () => {
          if (mountedRef.current && mediaRecorderRef.current) {
            stop();
          }
        };
      });
    });

    // 5. Start recording
    recorder.start(CHUNK_INTERVAL_MS);

    if (mountedRef.current) {
      setState("recording");
      setSessionId(newSessionId);
      setChunkCount(0);
      setStream(mergedStream);
    }
  }, [state, onChunk, cleanup, stop, onStop, micOnly]);

  // ─── pause / resume ────────────────────────────────────────────────────────
  const pause = useCallback(() => {
    if (
      state !== "recording" ||
      !mediaRecorderRef.current ||
      mediaRecorderRef.current.state !== "recording"
    )
      return;
    mediaRecorderRef.current.pause();
    if (mountedRef.current) setState("paused");
  }, [state]);

  const resume = useCallback(() => {
    if (
      state !== "paused" ||
      !mediaRecorderRef.current ||
      mediaRecorderRef.current.state !== "paused"
    )
      return;
    mediaRecorderRef.current.resume();
    if (mountedRef.current) setState("recording");
  }, [state]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      cleanup();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return {
    state,
    errorMessage,
    sessionId,
    chunkCount,
    stream,
    start,
    stop,
    pause,
    resume,
  };
}
