/**
 * AudioRecorder — browser component for meeting audio capture.
 *
 * Captures system audio (via getDisplayMedia) + microphone (via getUserMedia),
 * merges them in an AudioContext, and encodes Opus/WebM chunks every 2 s into
 * the IndexedDB chunk queue.
 *
 * Controls: Start · Pause/Resume · Stop
 *
 * Projects-u0qb: integrates LiveTranscriptPanel which subscribes to
 * WebSocket audio.transcripts.partial / final / ai.task.commands events for
 * the active session, showing real-time captions and extracted tasks.
 */

"use client";

import { useCallback, useState } from "react";
import { useAudioRecorder } from "@/hooks/use-audio-recorder";
import { useAudioChunkQueue } from "@/hooks/use-audio-chunk-queue";
import { useTranscriptStream } from "@/hooks/use-transcript-stream";
import { LiveTranscriptPanel } from "@/components/LiveTranscriptPanel";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

// Each session gets its own queue slot; we seed one when the component mounts
// and rotate it on Stop so the next Start is a fresh session.
// `active` tracks whether the session was ever started so we know when to
// show the transcript panel (not on the very first render before any recording).
function useSessionId() {
  const [id, setId] = useState<string>(() => crypto.randomUUID());
  const [active, setActive] = useState<string | null>(null);
  const rotate = useCallback(() => setId(crypto.randomUUID()), []);
  const activate = useCallback((currentId: string) => setActive(currentId), []);
  return [id, active, rotate, activate] as const;
}

// ─── pulse dot for "recording" indicator ──────────────────────────────────────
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

// ─── component ────────────────────────────────────────────────────────────────
interface AudioRecorderProps {
  /** Optional CSS class to apply to the outer card. */
  className?: string;
}

export function AudioRecorder({ className }: AudioRecorderProps) {
  const [sessionId, activeSessionId, rotateSession, activateSession] =
    useSessionId();

  const queue = useAudioChunkQueue(sessionId);

  const recorder = useAudioRecorder({
    onChunk: queue.enqueueChunk,
    onStop: () => {
      // After the session ends, rotate so the next recording is fresh.
      // We keep `activeSessionId` pointing at the just-finished session so
      // the transcript panel can still receive processing/done events.
      rotateSession();
    },
  });

  // Subscribe to WS transcript events for the session that is (or was) active.
  const transcriptState = useTranscriptStream(activeSessionId);

  const isIdle = recorder.state === "idle";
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
      {/* Header row */}
      <div className="flex items-center gap-2">
        <PulseDot active={isRecording} />
        <span className="text-sm font-medium text-card-foreground">
          {isIdle && "Audio Recorder"}
          {isRecording && "Recording…"}
          {isPaused && "Paused"}
          {isError && "Error"}
        </span>
      </div>

      {/* Error message */}
      {isError && recorder.errorMessage && (
        <p className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
          {recorder.errorMessage}
        </p>
      )}

      {/* Stats row (visible while active) */}
      {(isRecording || isPaused) && (
        <div className="flex gap-6 text-xs text-muted-foreground">
          <span>
            Chunks produced:{" "}
            <span className="font-mono font-semibold text-foreground">
              {recorder.chunkCount}
            </span>
          </span>
          <span>
            Pending upload:{" "}
            <span className="font-mono font-semibold text-foreground">
              {queue.pendingCount}
            </span>
          </span>
        </div>
      )}

      {/* Controls */}
      <div className="flex flex-wrap gap-2">
        {/* Start (idle or error) */}
        {(isIdle || isError) && (
          <Button
            variant="default"
            onClick={() => {
              activateSession(sessionId);
              recorder.start();
            }}
            className="gap-2"
          >
            <MicIcon />
            Start Recording
          </Button>
        )}

        {/* Pause */}
        {isRecording && (
          <Button variant="outline" onClick={recorder.pause}>
            Pause
          </Button>
        )}

        {/* Resume */}
        {isPaused && (
          <Button variant="outline" onClick={recorder.resume}>
            Resume
          </Button>
        )}

        {/* Stop */}
        {(isRecording || isPaused) && (
          <Button variant="destructive" onClick={recorder.stop}>
            Stop
          </Button>
        )}
      </div>

      {/* Hint */}
      {isIdle && (
        <p className="text-xs text-muted-foreground">
          Click <strong>Start Recording</strong> to capture system audio and
          microphone. You will be asked to share your screen/audio and grant mic
          access.
        </p>
      )}

      {/* Live transcript panel — appears once the session starts */}
      {activeSessionId && (
        <LiveTranscriptPanel state={transcriptState} />
      )}
    </div>
  );
}

// ─── inline icon ──────────────────────────────────────────────────────────────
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
