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
import { needsDisplayMediaForSystemAudio } from "@/lib/tauriEnv";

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
   * Capture the microphone via getUserMedia. Default true.
   */
  captureMic?: boolean;
  /**
   * Capture system / window audio. In browser this triggers the
   * getDisplayMedia screen-share picker (audio-only is unsupported, so we
   * request video and drop the tracks). Inside Tauri the native OS loopback
   * source is used and no picker appears. Default false.
   */
  captureSystem?: boolean;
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
  /**
   * Graceful stop. Resolves AFTER the MediaRecorder fires its final
   * ondataavailable, the onChunk(...) callback for that final chunk has
   * settled, and audio resources have been torn down. Callers should await
   * this before draining the upload queue and finalising the session.
   */
  stop: () => Promise<void>;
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
  const {
    onChunk,
    onStop,
    captureMic = true,
    captureSystem = false,
  } = options;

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
  // Tracks the most recent ondataavailable handler promise so a graceful stop
  // can wait for the final chunk's onChunk(...) to enqueue before tearing down.
  const inFlightChunkPromiseRef = useRef<Promise<void> | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  // ─── teardown helper ───────────────────────────────────────────────────────
  // Closes streams + audio context. Does NOT call mediaRecorder.stop() — the
  // caller is responsible for that and for awaiting the final ondataavailable
  // BEFORE the source tracks die (otherwise the trailing chunk is lost).
  const teardown = useCallback(() => {
    mediaRecorderRef.current = null;
    [displayStreamRef, micStreamRef, mergedStreamRef].forEach((ref) => {
      ref.current?.getTracks().forEach((t) => t.stop());
      ref.current = null;
    });
    if (audioCtxRef.current) {
      audioCtxRef.current.close().catch(() => {});
      audioCtxRef.current = null;
    }
  }, []);

  // Forceful, synchronous teardown — used for unmount + onerror paths where
  // we cannot wait. Trailing chunk may be lost; that's the trade-off for
  // not blocking React unmount.
  const forceCleanup = useCallback(() => {
    if (mediaRecorderRef.current) {
      try {
        if (mediaRecorderRef.current.state !== "inactive") {
          mediaRecorderRef.current.stop();
        }
      } catch (_) {
        // ignore
      }
    }
    teardown();
  }, [teardown]);

  // ─── stop (public, graceful) ───────────────────────────────────────────────
  // Resolves after: (1) MediaRecorder fires onstop, (2) the final
  // ondataavailable's onChunk(...) settles, (3) tracks + AudioContext are
  // torn down. The 1.5s sleep + tear-down race is replaced by an event-driven
  // wait so no chunk is dropped on the floor.
  const stop = useCallback(async (): Promise<void> => {
    const recorder = mediaRecorderRef.current;

    if (recorder && recorder.state !== "inactive") {
      await new Promise<void>((resolve) => {
        const handleStop = async () => {
          // The final ondataavailable handler may still be awaiting
          // onChunk → IDB put. Wait for that promise to settle.
          if (inFlightChunkPromiseRef.current) {
            try {
              await inFlightChunkPromiseRef.current;
            } catch {
              // onChunk failure is logged elsewhere; do not block stop.
            }
          }
          resolve();
        };
        recorder.addEventListener("stop", handleStop, { once: true });
        try {
          recorder.stop();
        } catch {
          // If stop throws (already inactive), resolve immediately.
          resolve();
        }
      });
    }

    teardown();
    if (mountedRef.current) {
      setState("idle");
      setSessionId(null);
      setStream(null);
      sequenceRef.current = 0;
    }
    onStop?.();
  }, [teardown, onStop]);

  // ─── start ─────────────────────────────────────────────────────────────────
  const start = useCallback(async () => {
    // Guard: don't start if already running
    if (state === "recording" || state === "paused") return;

    setErrorMessage(null);

    if (!captureMic && !captureSystem) {
      if (mountedRef.current) {
        setState("error");
        setErrorMessage(
          "At least one audio source must be enabled (microphone or system audio)."
        );
      }
      return;
    }

    // 1. Capture display audio (system audio).
    // Spec requires `video: true` for getDisplayMedia (audio-only is unsupported
    // in Chromium and rejected with NotSupportedError). We request video to satisfy
    // the API, then drop the video tracks immediately. If the user cancels the
    // picker, denies permission, or the browser doesn't support display capture
    // (Firefox/Safari), we fall back to mic-only recording so phase-1 demo works
    // everywhere.
    //
    // Inside Tauri: getDisplayMedia is skipped entirely. The OS-level audio
    // loopback device (PipeWire monitor source on Linux, Core Audio on macOS)
    // is accessible via getUserMedia without any screen-share picker.
    let displayStream: MediaStream | null = null;
    if (captureSystem && needsDisplayMediaForSystemAudio()) {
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

    // 2. Capture microphone (skipped if user disabled mic capture)
    let micStream: MediaStream | null = null;
    if (captureMic) {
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
    }

    // Guard: both sources unavailable (e.g. system-only request fell back to
    // null because the user cancelled the picker). Surface as error.
    if (!displayStream && !micStream) {
      if (mountedRef.current) {
        setState("error");
        setErrorMessage(
          "No audio source available — system audio was cancelled and microphone is disabled."
        );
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

    const micTracks = micStream?.getAudioTracks() ?? [];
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

    recorder.ondataavailable = (event) => {
      if (!event.data || event.data.size === 0) return;
      const seq = sequenceRef.current++;
      const blob = event.data;
      // Track the latest in-flight chunk so stop() can await it.
      const promise = (async () => {
        try {
          await onChunk(seq, blob);
          if (mountedRef.current) {
            setChunkCount((c) => c + 1);
          }
        } catch (err) {
          console.error("[AudioRecorder] Failed to enqueue chunk:", err);
        }
      })();
      inFlightChunkPromiseRef.current = promise;
    };

    recorder.onerror = () => {
      if (mountedRef.current) {
        setState("error");
        setErrorMessage("MediaRecorder error — recording stopped.");
      }
      forceCleanup();
      onStop?.();
    };

    // Handle stream ending (e.g. user stops screen share or unplugs mic)
    [displayStream, micStream].forEach((stream) => {
      stream?.getTracks().forEach((track) => {
        track.onended = () => {
          if (mountedRef.current && mediaRecorderRef.current) {
            // Fire-and-forget — track-ended is a void callback. The graceful
            // stop still runs to completion in the background.
            void stop();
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
  }, [state, onChunk, forceCleanup, stop, onStop, captureMic, captureSystem]);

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

  // Cleanup on unmount — uses forceCleanup so we don't block React unmount
  // waiting on the recorder's onstop event.
  useEffect(() => {
    return () => {
      forceCleanup();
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
