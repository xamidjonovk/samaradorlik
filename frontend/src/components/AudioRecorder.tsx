/**
 * AudioRecorder — browser component for meeting audio capture.
 *
 * Flow:
 *  1. User clicks Start → POST /api/v1/audio/sessions → server returns id
 *  2. getDisplayMedia + getUserMedia → MediaRecorder produces 2s Opus chunks
 *  3. Each chunk → IndexedDB queue → SW triggered → POST /chunks/{id}
 *  4. Stop → PATCH /sessions/{id}/end → server fires AI analysis
 *
 * Pending chunks survive tab close / network drop because the SW reads
 * them from IDB on its next pass.
 */

"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useAudioRecorder } from "@/hooks/use-audio-recorder";
import { useAudioUploadSW } from "@/hooks/use-audio-upload-sw";
import { useTrayEvents } from "@/hooks/use-tray-events";
import { useMeetingHeartbeat } from "@/hooks/use-meeting-heartbeat";
import { AudioVisualizer } from "@/components/AudioVisualizer";
import { Button } from "@/components/ui/button";
import { createAudioSession, endAudioSession, tagSessionTemplate } from "@/lib/audioApi";
import { getBySession } from "@/lib/audioChunkQueueAdapter";
import { triggerSWUpload } from "@/lib/audioUploadSW";
import { triggerTauriUpload } from "@/lib/audioUploadTauri";
import { cn } from "@/lib/utils";
import { isTauri } from "@/lib/tauriEnv";

// Hard cap so a stuck back-off loop cannot hang the UI forever. After this
// the session is finalised even if some chunks are still pending — they will
// have been dropped by the SW (404/409/410) and will not corrupt the recording
// since the server already has every successfully uploaded chunk.
const DRAIN_TIMEOUT_MS = 30_000;
// Poll cadence for the upload queue. 200ms keeps the wait responsive without
// hammering IDB.
const DRAIN_POLL_MS = 200;

/**
 * Wait until every chunk for this session has been ACKed by the server (i.e.
 * deleted from the IDB queue). Re-triggers the SW each pass in case it is
 * idle. Resolves on empty queue or when the timeout expires.
 */
async function drainUploadQueue(sessionId: string): Promise<{
  drained: boolean;
  remaining: number;
}> {
  const start = Date.now();
  while (true) {
    const pending = await getBySession(sessionId);
    if (pending.length === 0) {
      return { drained: true, remaining: 0 };
    }
    if (Date.now() - start > DRAIN_TIMEOUT_MS) {
      return { drained: false, remaining: pending.length };
    }
    // Nudge the active uploader — SW in browser, main-thread loop in Tauri
    if (isTauri()) {
      triggerTauriUpload();
    } else {
      triggerSWUpload();
    }
    await new Promise((r) => setTimeout(r, DRAIN_POLL_MS));
  }
}

function PulseDot({ active }: { active: boolean }) {
  return (
    <span
      className={cn(
        "inline-block h-3 w-3 rounded-full transition-colors",
        active ? "animate-pulse bg-red-500" : "bg-muted-foreground/40"
      )}
    />
  );
}

interface AudioRecorderProps {
  className?: string;
  /** Initial state for the microphone toggle. Default true. */
  defaultCaptureMic?: boolean;
  /**
   * Initial state for the system / window audio toggle. Default false.
   * In a browser this triggers the screen-share picker; in Tauri it uses
   * the OS loopback source.
   */
  defaultCaptureSystem?: boolean;
  /**
   * Called after the session end API succeeds.  Receives the server-issued
   * session id so the parent can show the AI review panel.
   */
  onSessionEnd?: (sessionId: string) => void;
  /**
   * Optional recurring meeting template id to tag the session with immediately
   * after creation.  Fed into the Gemini prompt for smarter extraction.
   * projects-asi3
   */
  templateId?: string | null;
}

export function AudioRecorder({
  className,
  defaultCaptureMic = true,
  defaultCaptureSystem = false,
  onSessionEnd,
  templateId,
}: AudioRecorderProps) {
  const [captureMic, setCaptureMic] = useState(defaultCaptureMic);
  const [captureSystem, setCaptureSystem] = useState(defaultCaptureSystem);
  // Server-issued session id; null until Start succeeds.
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  // True while we are waiting for trailing chunks to upload + the end-session
  // call to complete. Disables the Stop button so users cannot double-click.
  const [finalizing, setFinalizing] = useState(false);
  const [pendingRemaining, setPendingRemaining] = useState<number | null>(null);

  // Mirror sessionId into a ref so the recorder's onChunk closure (captured
  // when start() is called) can read the latest id even after re-renders.
  const sessionIdRef = useRef<string | null>(null);

  const uploader = useAudioUploadSW(sessionId ?? "");

  // Recorder feeds chunks to the SW uploader. We pass the live sessionId from
  // the ref because the chunk callback survives across renders.
  const recorder = useAudioRecorder({
    captureMic,
    captureSystem,
    onChunk: (sequence, blob) => {
      const sid = sessionIdRef.current;
      if (!sid) {
        // Should never happen — start() awaits createAudioSession before
        // recording begins. Drop the chunk and warn so we notice.
        console.warn("[AudioRecorder] chunk produced without an active session");
        return Promise.reject(new Error("no active session"));
      }
      return uploader.enqueueAndUpload(sid, sequence, blob);
    },
    onStop: () => {
      // End-of-session API is fired from the Stop button handler so we can
      // guarantee it runs before the recorder ref is cleared.
    },
  });

  // Meeting heartbeat WS — keeps session alive; server starts grace timer on drop.
  const { connectionLost } = useMeetingHeartbeat(sessionId);

  const handleStart = useCallback(async () => {
    setCreateError(null);
    setCreating(true);
    try {
      const session = await createAudioSession();
      sessionIdRef.current = session.id;
      setSessionId(session.id);
      // Tag with recurring template if provided (projects-asi3)
      if (templateId) {
        try {
          await tagSessionTemplate(session.id, templateId);
        } catch (e) {
          // Non-fatal: session proceeds without template context
          console.warn("[AudioRecorder] template tag failed:", e);
        }
      }
      await recorder.start(session.id);
    } catch (err) {
      setCreateError((err as Error).message);
    } finally {
      setCreating(false);
    }
  }, [recorder]);

  // Rehydrate from the recorder singleton if a recording is already active
  // when this component mounts (e.g. user navigated away mid-recording and
  // came back). Without this, the panel would show "idle" while the
  // singleton is still capturing in the background.
  useEffect(() => {
    if (recorder.sessionId && !sessionId) {
      sessionIdRef.current = recorder.sessionId;
      setSessionId(recorder.sessionId);
    }
  }, [recorder.sessionId, sessionId]);

  const handleStop = useCallback(async () => {
    if (finalizing) return;
    setFinalizing(true);
    setPendingRemaining(null);
    try {
      // 1. Stop MediaRecorder. The new graceful stop awaits the final
      //    ondataavailable and the onChunk(...) promise it triggered, so by
      //    the time this resolves every chunk is in IDB.
      await recorder.stop();

      if (!sessionId) return;

      // 2. Drain the upload queue. Polls IDB until all chunks for this
      //    session have been ACKed (deleted from the queue), nudging the SW
      //    each pass. Replaces the old fixed 1.5s sleep that raced with
      //    actual upload time and triggered 409s for trailing chunks.
      const result = await drainUploadQueue(sessionId);
      if (!result.drained) {
        console.warn(
          `[AudioRecorder] Drain timed out — ${result.remaining} chunk(s) still pending. Finalising session anyway.`
        );
        setPendingRemaining(result.remaining);
      }

      // 3. Mark session DONE. Server now safely emits AI analysis with the
      //    full transcript because every chunk landed before this call.
      await endAudioSession(sessionId);
      onSessionEnd?.(sessionId);
    } catch (err) {
      console.error("[AudioRecorder] handleStop failed:", err);
    } finally {
      setFinalizing(false);
    }
    // Keep sessionId so transcript panel can still show final results.
  }, [recorder, sessionId, onSessionEnd, finalizing]);

  // Wire tray-menu events (pause / stop) to the recorder when inside Tauri.
  // Also keeps the tray icon colour in sync with recording state.
  // Placed after handleStop so the ref in useTrayEvents captures the real fn.
  useTrayEvents({
    state: recorder.state,
    pause: recorder.pause,
    stop: handleStop,
  });

  const isIdle = recorder.state === "idle" && !sessionId;
  const isRecording = recorder.state === "recording";
  const isPaused = recorder.state === "paused";
  const isError = recorder.state === "error";
  // Recorder finished but the parent kept sessionId so the transcript panel
  // can still render. Show an explicit "ended" header + a button to clear
  // the panel and go back to the fresh-idle layout.
  const isEnded = recorder.state === "idle" && !!sessionId && !finalizing;

  const resetForNewSession = useCallback(() => {
    sessionIdRef.current = null;
    setSessionId(null);
    setPendingRemaining(null);
    setCreateError(null);
  }, []);

  return (
    <div
      className={cn(
        "flex flex-col gap-4 rounded-xl border bg-card p-5 shadow-sm",
        className
      )}
    >
      <div className="flex items-center gap-2">
        <PulseDot active={isRecording} />
        <span className="text-sm font-medium text-card-foreground">
          {finalizing && "Finalizing — uploading remaining chunks…"}
          {!finalizing && isIdle && "Audio Recorder"}
          {!finalizing && creating && "Sessiya yaratilmoqda…"}
          {!finalizing && isRecording && "Recording…"}
          {!finalizing && isPaused && "Paused"}
          {!finalizing && isError && "Error"}
          {isEnded && "Sessiya yakunlandi"}
        </span>
      </div>

      {pendingRemaining !== null && pendingRemaining > 0 && (
        <p className="rounded-md bg-amber-100 px-3 py-2 text-xs text-amber-900 dark:bg-amber-900/20 dark:text-amber-200">
          {pendingRemaining} chunk(s) did not upload before timeout. The
          recording is saved up to the last successful chunk.
        </p>
      )}

      {(createError || (isError && recorder.errorMessage)) && (
        <p className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
          {createError ?? recorder.errorMessage}
        </p>
      )}

      {uploader.lastError && (
        <p className="rounded-md bg-amber-100 px-3 py-2 text-xs text-amber-900 dark:bg-amber-900/20 dark:text-amber-200">
          Upload retry: {uploader.lastError}
        </p>
      )}

      {(isRecording || isPaused) && (
        <AudioVisualizer stream={isRecording ? recorder.stream : null} />
      )}

      {(isRecording || isPaused) && (
        <div className="flex gap-6 text-xs text-muted-foreground">
          <span>
            Chunks produced:{" "}
            <span className="font-mono font-semibold text-foreground">
              {recorder.chunkCount}
            </span>
          </span>
          <span>
            Server ACKed:{" "}
            <span className="font-mono font-semibold text-foreground">
              {uploader.ackedCount}
            </span>
          </span>
        </div>
      )}

      {(isIdle || isError) && (
        <div className="flex flex-col gap-2 rounded-md border bg-muted/30 p-3">
          <p className="text-xs font-medium text-muted-foreground">
            Audio sources
          </p>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="h-4 w-4 accent-primary"
              checked={captureMic}
              onChange={(e) => setCaptureMic(e.target.checked)}
            />
            <span>Microphone</span>
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="h-4 w-4 accent-primary"
              checked={captureSystem}
              onChange={(e) => setCaptureSystem(e.target.checked)}
            />
            <span>
              System / window audio
              {!isTauri() && (
                <span className="ml-1 text-xs text-muted-foreground">
                  (browser will ask to share a window/tab)
                </span>
              )}
            </span>
          </label>
          {!captureMic && !captureSystem && (
            <p className="text-xs text-destructive">
              Select at least one source.
            </p>
          )}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {(isIdle || isError) && (
          <Button
            variant="default"
            disabled={creating || (!captureMic && !captureSystem)}
            onClick={handleStart}
            className="gap-2"
          >
            <MicIcon />
            {creating ? "Starting…" : "Start Recording"}
          </Button>
        )}

        {isRecording && (
          <Button variant="outline" onClick={recorder.pause}>
            Pause
          </Button>
        )}

        {isPaused && (
          <Button variant="outline" onClick={recorder.resume}>
            Resume
          </Button>
        )}

        {isEnded && (
          <Button
            variant="default"
            onClick={resetForNewSession}
            className="gap-2"
          >
            <MicIcon />
            Yangi sessiya
          </Button>
        )}

        {(isRecording || isPaused) && (
          <Button
            variant="destructive"
            onClick={handleStop}
            disabled={finalizing}
          >
            {finalizing ? "Finalizing…" : "Stop"}
          </Button>
        )}
      </div>

      {isIdle && (
        <p className="text-xs text-muted-foreground">
          {isTauri()
            ? "Native OS audio access — no screen-share prompt."
            : captureSystem
              ? "Browser will ask to share a window/tab for system audio, plus mic permission if enabled."
              : captureMic
                ? "Browser will ask for microphone permission."
                : "Pick at least one source above."}
        </p>
      )}

      {(isRecording || isPaused) && connectionLost && (
        <p className="text-xs text-destructive">
          Aloqa uzildi — yozish davom etmoqda, 2 daqiqadan so&apos;ng avtomatik yakunlanadi.
        </p>
      )}
    </div>
  );
}

function MicIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
      <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
      <line x1="12" x2="12" y1="19" y2="22" />
    </svg>
  );
}
