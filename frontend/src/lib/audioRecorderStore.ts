"use client";

import type { AudioChunkRecord } from "@/lib/audioChunkQueue";
import { needsDisplayMediaForSystemAudio } from "@/lib/tauriEnv";

// Two-second chunks made a 20-second clip pay for 10 HTTP + DB + MinIO + Kafka
// round-trips. Ten seconds cuts that overhead by 5x while keeping the maximum
// unpersisted crash-loss window bounded to ten seconds.
const CHUNK_INTERVAL_MS = 10_000;
const PREFERRED_MIME =
  typeof MediaRecorder !== "undefined" &&
  MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
    ? "audio/webm;codecs=opus"
    : "audio/webm";

export type RecorderState = "idle" | "recording" | "paused" | "error";

export interface RecorderSnapshot {
  state: RecorderState;
  errorMessage: string | null;
  sessionId: string | null;
  chunkCount: number;
  stream: MediaStream | null;
}

export interface RecorderStartOptions {
  captureMic: boolean;
  captureSystem: boolean;
  sessionId: string;
}

export type ChunkHandler = (
  sequence: number,
  blob: Blob,
) => Promise<AudioChunkRecord>;
export type StopHandler = () => void;

const initialSnapshot: RecorderSnapshot = {
  state: "idle",
  errorMessage: null,
  sessionId: null,
  chunkCount: 0,
  stream: null,
};

let snapshot: RecorderSnapshot = initialSnapshot;
const subscribers = new Set<() => void>();

let mediaRecorder: MediaRecorder | null = null;
let displayStream: MediaStream | null = null;
let micStream: MediaStream | null = null;
let mergedStream: MediaStream | null = null;
let audioCtx: AudioContext | null = null;
let sequence = 0;
let onChunkHandler: ChunkHandler | null = null;
let onStopHandler: StopHandler | null = null;
let inFlightChunkPromise: Promise<void> | null = null;

function emit() {
  for (const fn of subscribers) fn();
}

function set(next: Partial<RecorderSnapshot>) {
  snapshot = { ...snapshot, ...next };
  emit();
}

function teardown() {
  mediaRecorder = null;
  for (const s of [displayStream, micStream, mergedStream]) {
    s?.getTracks().forEach((t) => t.stop());
  }
  displayStream = null;
  micStream = null;
  mergedStream = null;
  if (audioCtx) {
    audioCtx.close().catch(() => {});
    audioCtx = null;
  }
}

export const audioRecorder = {
  subscribe(fn: () => void): () => void {
    subscribers.add(fn);
    return () => {
      subscribers.delete(fn);
    };
  },
  getSnapshot(): RecorderSnapshot {
    return snapshot;
  },
  setOnChunk(fn: ChunkHandler | null) {
    onChunkHandler = fn;
  },
  setOnStop(fn: StopHandler | null) {
    onStopHandler = fn;
  },
  isActive(): boolean {
    return snapshot.state === "recording" || snapshot.state === "paused";
  },

  async start(opts: RecorderStartOptions): Promise<void> {
    if (snapshot.state === "recording" || snapshot.state === "paused") return;
    set({ errorMessage: null });
    const { captureMic, captureSystem, sessionId } = opts;

    if (!captureMic && !captureSystem) {
      set({
        state: "error",
        errorMessage:
          "At least one audio source must be enabled (microphone or system audio).",
      });
      return;
    }

    let _display: MediaStream | null = null;
    if (captureSystem && needsDisplayMediaForSystemAudio()) {
      try {
        _display = await navigator.mediaDevices.getDisplayMedia({
          video: true,
          audio: true,
        });
        _display.getVideoTracks().forEach((t) => t.stop());
      } catch (err) {
        console.warn(
          "[AudioRecorder] System audio unavailable, falling back to mic-only:",
          (err as Error).message,
        );
        _display = null;
      }
    }

    let _mic: MediaStream | null = null;
    if (captureMic) {
      try {
        _mic = await navigator.mediaDevices.getUserMedia({ audio: true });
      } catch (err) {
        _display?.getTracks().forEach((t) => t.stop());
        const msg =
          err instanceof DOMException && err.name === "NotAllowedError"
            ? "Microphone permission denied."
            : `Could not access microphone: ${(err as Error).message}`;
        set({ state: "error", errorMessage: msg });
        return;
      }
    }

    if (!_display && !_mic) {
      set({
        state: "error",
        errorMessage:
          "No audio source available — system audio was cancelled and microphone is disabled.",
      });
      return;
    }

    const ctx = new AudioContext();
    const dest = ctx.createMediaStreamDestination();
    const dispTracks = _display?.getAudioTracks() ?? [];
    if (dispTracks.length > 0) {
      ctx
        .createMediaStreamSource(new MediaStream(dispTracks))
        .connect(dest);
    }
    const micTracks = _mic?.getAudioTracks() ?? [];
    if (micTracks.length > 0) {
      ctx.createMediaStreamSource(new MediaStream(micTracks)).connect(dest);
    }

    displayStream = _display;
    micStream = _mic;
    mergedStream = dest.stream;
    audioCtx = ctx;
    sequence = 0;

    const recorder = new MediaRecorder(dest.stream, {
      mimeType: PREFERRED_MIME,
    });
    mediaRecorder = recorder;

    recorder.ondataavailable = (event) => {
      if (!event.data || event.data.size === 0) return;
      const seq = sequence++;
      const blob = event.data;
      // Count produced synchronously — read+write here is atomic (single-threaded
      // event loop), so two callbacks cannot interleave. Doing it after `await`
      // raced and undercounted (each parallel handler read same stale snapshot).
      set({ chunkCount: snapshot.chunkCount + 1 });
      const handler = onChunkHandler;
      if (!handler) {
        console.warn(
          "[AudioRecorder] chunk produced but no onChunk handler bound",
        );
        return;
      }
      const promise = (async () => {
        try {
          await handler(seq, blob);
        } catch (err) {
          console.error("[AudioRecorder] Failed to enqueue chunk:", err);
        }
      })();
      inFlightChunkPromise = promise;
    };

    recorder.onerror = () => {
      set({
        state: "error",
        errorMessage: "MediaRecorder error — recording stopped.",
      });
      try {
        if (mediaRecorder && mediaRecorder.state !== "inactive") {
          mediaRecorder.stop();
        }
      } catch {
        // ignore
      }
      teardown();
      onStopHandler?.();
    };

    [_display, _mic].forEach((s) => {
      s?.getTracks().forEach((track) => {
        track.onended = () => {
          if (mediaRecorder) void audioRecorder.stop();
        };
      });
    });

    recorder.start(CHUNK_INTERVAL_MS);
    set({
      state: "recording",
      sessionId,
      chunkCount: 0,
      stream: dest.stream,
    });
  },

  async stop(): Promise<void> {
    const recorder = mediaRecorder;
    if (recorder && recorder.state !== "inactive") {
      await new Promise<void>((resolve) => {
        const handleStop = async () => {
          if (inFlightChunkPromise) {
            try {
              await inFlightChunkPromise;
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
          resolve();
        }
      });
    }
    teardown();
    sequence = 0;
    set({
      state: "idle",
      sessionId: null,
      stream: null,
      chunkCount: 0,
    });
    onStopHandler?.();
  },

  pause() {
    if (
      snapshot.state !== "recording" ||
      !mediaRecorder ||
      mediaRecorder.state !== "recording"
    )
      return;
    mediaRecorder.pause();
    set({ state: "paused" });
  },

  resume() {
    if (
      snapshot.state !== "paused" ||
      !mediaRecorder ||
      mediaRecorder.state !== "paused"
    )
      return;
    mediaRecorder.resume();
    set({ state: "recording" });
  },
};
