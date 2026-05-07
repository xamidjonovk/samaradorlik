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

import { useCallback, useRef, useState } from "react";
import { useAudioRecorder } from "@/hooks/use-audio-recorder";
import { useAudioUploadSW } from "@/hooks/use-audio-upload-sw";
import { useTranscriptStream } from "@/hooks/use-transcript-stream";
import { AudioVisualizer } from "@/components/AudioVisualizer";
import { LiveTranscriptPanel } from "@/components/LiveTranscriptPanel";
import { Button } from "@/components/ui/button";
import { createAudioSession, endAudioSession } from "@/lib/audioApi";
import { cn } from "@/lib/utils";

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
  /**
   * If true, the recorder skips the screen-share picker and only captures
   * the microphone. `/meetings` uses this — system audio is opt-in elsewhere.
   */
  micOnly?: boolean;
  /**
   * Called after the session end API succeeds.  Receives the server-issued
   * session id so the parent can show the AI review panel.
   */
  onSessionEnd?: (sessionId: string) => void;
}

export function AudioRecorder({
  className,
  micOnly = false,
  onSessionEnd,
}: AudioRecorderProps) {
  // Server-issued session id; null until Start succeeds.
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // Mirror sessionId into a ref so the recorder's onChunk closure (captured
  // when start() is called) can read the latest id even after re-renders.
  const sessionIdRef = useRef<string | null>(null);

  const uploader = useAudioUploadSW(sessionId ?? "");

  // Recorder feeds chunks to the SW uploader. We pass the live sessionId from
  // the ref because the chunk callback survives across renders.
  const recorder = useAudioRecorder({
    micOnly,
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

  // Live transcript subscribes to WS events for the active session.
  const transcriptState = useTranscriptStream(sessionId);

  const handleStart = useCallback(async () => {
    setCreateError(null);
    setCreating(true);
    try {
      const session = await createAudioSession();
      sessionIdRef.current = session.id;
      setSessionId(session.id);
      await recorder.start();
    } catch (err) {
      setCreateError((err as Error).message);
    } finally {
      setCreating(false);
    }
  }, [recorder]);

  const handleStop = useCallback(async () => {
    recorder.stop();
    if (sessionId) {
      try {
        // Give MediaRecorder.stop() time to flush its final ondataavailable
        // and the SW one upload cycle, so trailing chunks reach the server
        // before we mark the session DONE (which would 409 them otherwise).
        await new Promise((r) => setTimeout(r, 1500));
        await endAudioSession(sessionId);
        onSessionEnd?.(sessionId);
      } catch (err) {
        console.error("[AudioRecorder] endAudioSession failed:", err);
      }
    }
    // Keep sessionId so transcript panel can still show final results.
  }, [recorder, sessionId, onSessionEnd]);

  const isIdle = recorder.state === "idle" && !sessionId;
  const isRecording = recorder.state === "recording";
  const isPaused = recorder.state === "paused";
  const isError = recorder.state === "error";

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
          {isIdle && "Audio Recorder"}
          {creating && "Sessiya yaratilmoqda…"}
          {isRecording && "Recording…"}
          {isPaused && "Paused"}
          {isError && "Error"}
        </span>
      </div>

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

      <div className="flex flex-wrap gap-2">
        {(isIdle || isError) && (
          <Button
            variant="default"
            disabled={creating}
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

        {(isRecording || isPaused) && (
          <Button variant="destructive" onClick={handleStop}>
            Stop
          </Button>
        )}
      </div>

      {isIdle && (
        <p className="text-xs text-muted-foreground">
          Click <strong>Start Recording</strong> to capture system audio and
          microphone. You will be asked to share your screen/audio and grant
          mic access.
        </p>
      )}

      {sessionId && <LiveTranscriptPanel state={transcriptState} />}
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
