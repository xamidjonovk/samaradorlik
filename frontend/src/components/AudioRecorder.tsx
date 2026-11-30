/**
 * AudioRecorder — browser component for meeting audio capture.
 *
 * Flow:
 *  1. User clicks Start → POST /api/v1/audio/sessions → server returns id
 *  2. getDisplayMedia + getUserMedia → MediaRecorder produces 10s Opus chunks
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
import {
  createAudioSession,
  endAudioSession,
  tagSessionTemplate,
  uploadMeetingDocument,
} from "@/lib/audioApi";
import { getBySession } from "@/lib/audioChunkQueueAdapter";
import { triggerSWUpload } from "@/lib/audioUploadSW";
import { triggerTauriUpload } from "@/lib/audioUploadTauri";
import { cn } from "@/lib/utils";
import { isTauri } from "@/lib/tauriEnv";

// Hard cap so a stuck back-off loop cannot hang the UI forever. After this
// the session is finalised even if some chunks are still pending — they will
// have been dropped by the SW (404/409/410) and will not corrupt the recording
// since the server already has every successfully uploaded chunk.
const DRAIN_TIMEOUT_MS = 60_000;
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

// Static bar heights for the idle-state waveform placeholder (matches W5).
const IDLE_BARS = [20, 55, 80, 40, 95, 65, 30, 75, 50, 88, 35, 60, 25, 70, 45];

/** mm:ss, or h:mm:ss past an hour. */
function formatElapsed(totalSeconds: number): string {
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.floor((totalSeconds % 3600) / 60);
  const s = totalSeconds % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

/** Material Symbols Rounded glyph — used for the W5 transport controls. */
function MSIcon({ name, size = 24 }: { name: string; size?: number }) {
  return (
    <span
      className="font-[Material_Symbols_Rounded] leading-none text-white"
      style={{ fontFamily: "'Material Symbols Rounded'", fontSize: size }}
    >
      {name}
    </span>
  );
}

/**
 * W5 audio-source toggle chip (mic / system). Active = purple fill + ring;
 * inactive = translucent. Purely toggles the parent capture flag.
 */
function SourceChip({
  icon,
  label,
  active,
  onClick,
}: {
  icon: string;
  label: string;
  active: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={cn(
        "flex items-center gap-2 rounded-[12px] px-4 py-2.5 text-[13px] font-semibold transition-all border",
        active
          ? "bg-[#7C5CFC] border-transparent text-white shadow-[0_0_0_3px_rgba(124,92,252,.25)]"
          : "bg-white/[.06] border-white/10 text-[#C9D0E0] hover:bg-white/[.1]"
      )}
    >
      <span
        className="font-[Material_Symbols_Rounded] text-[19px] leading-none"
        style={{ fontFamily: "'Material Symbols Rounded'" }}
      >
        {icon}
      </span>
      {label}
      {active && (
        <span
          className="font-[Material_Symbols_Rounded] text-[16px] leading-none ml-0.5"
          style={{ fontFamily: "'Material Symbols Rounded'" }}
        >
          check
        </span>
      )}
    </button>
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
  const [documentUploading, setDocumentUploading] = useState(false);
  const [pendingRemaining, setPendingRemaining] = useState<number | null>(null);
  const documentInputRef = useRef<HTMLInputElement>(null);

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

  const handleDocumentUpload = useCallback(
    async (file: File | undefined) => {
      if (!file || documentUploading) return;
      setCreateError(null);
      setDocumentUploading(true);
      try {
        const session = await uploadMeetingDocument(file);
        sessionIdRef.current = session.id;
        setSessionId(session.id);
        onSessionEnd?.(session.id);
      } catch (err) {
        setCreateError((err as Error).message);
      } finally {
        setDocumentUploading(false);
        if (documentInputRef.current) documentInputRef.current.value = "";
      }
    },
    [documentUploading, onSessionEnd]
  );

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

  // ── Elapsed timer (W5 dark shell shows a running mm:ss / hh:mm:ss clock) ──
  // Ticks only while actively recording; pauses on pause; resets on a new
  // session. Purely presentational — decoupled from the chunk pipeline.
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    if (!isRecording) return;
    const t = setInterval(() => setElapsed((e) => e + 1), 1000);
    return () => clearInterval(t);
  }, [isRecording]);

  const resetForNewSession = useCallback(() => {
    sessionIdRef.current = null;
    setSessionId(null);
    setPendingRemaining(null);
    setCreateError(null);
    setElapsed(0);
  }, []);

  // W5 status line under the timer.
  const statusText = finalizing
    ? "YAKUNLANMOQDA"
    : documentUploading
      ? "HUJJAT YUKLANMOQDA"
      : isRecording
        ? "YOZILMOQDA"
        : isPaused
          ? "TO'XTATILGAN"
          : creating
            ? "SESSIYA YARATILMOQDA"
            : isEnded
              ? "SESSIYA YAKUNLANDI"
              : isError
                ? "XATOLIK"
                : "TAYYOR";

  const live = isRecording || isPaused;

  return (
    <div
      className={cn(
        "rounded-[20px] p-6 sm:p-7 text-center",
        "bg-[linear-gradient(160deg,#20233F,#12142B)] shadow-[0_12px_32px_-20px_rgba(20,24,60,.4)]",
        className
      )}
    >
      {/* status pill */}
      <div
        className={cn(
          "inline-flex items-center justify-center gap-2 text-[13px] font-bold tracking-[.4px]",
          isRecording ? "text-[#FF8FA3]" : "text-[#9AA6C7]"
        )}
      >
        <span
          className={cn(
            "h-2 w-2 rounded-full",
            isRecording
              ? "bg-[#FB7185] animate-[dline_1.4s_infinite]"
              : isPaused
                ? "bg-[#FBBF24]"
                : "bg-[#6B7290]"
          )}
        />
        {statusText}
      </div>

      {/* timer */}
      <div className="font-mono text-[40px] sm:text-[44px] font-bold tracking-[1px] text-white mt-3.5 mb-5">
        {formatElapsed(elapsed)}
      </div>

      {/* waveform (live) OR idle placeholder bars */}
      {live ? (
        <div className="mb-6 flex items-end justify-center gap-[3px] h-14 text-[#7C9BFF]">
          <AudioVisualizer
            stream={isRecording ? recorder.stream : null}
            className="w-full h-14 text-[#7C9BFF]"
          />
        </div>
      ) : (
        <div className="mb-6 flex items-end justify-center gap-[3px] h-14 opacity-60">
          {IDLE_BARS.map((h, i) => (
            <span
              key={i}
              className="w-1 rounded-[3px] bg-[#3A3F63]"
              style={{ height: `${h}%` }}
            />
          ))}
        </div>
      )}

      {/* transport controls — circular, W5 */}
      <div className="flex items-center justify-center gap-5">
        {(isIdle || isError) && (
          <button
            type="button"
            disabled={creating || documentUploading || (!captureMic && !captureSystem)}
            onClick={handleStart}
            className={cn(
              "h-[74px] w-[74px] rounded-full flex items-center justify-center",
              "bg-[#7C5CFC] shadow-[0_0_0_8px_rgba(124,92,252,.2)] transition-transform",
              "hover:scale-105 disabled:opacity-40 disabled:hover:scale-100",
              !creating && "animate-[micpulse_2.4s_infinite]"
            )}
            aria-label={creating ? "Boshlanyapti" : "Yozishni boshlash"}
          >
            <MSIcon name={creating ? "hourglass_top" : "mic"} size={32} />
          </button>
        )}

        {isRecording && (
          <button
            type="button"
            onClick={recorder.pause}
            className="h-[52px] w-[52px] rounded-full bg-white/10 flex items-center justify-center hover:bg-white/20 transition-colors"
            aria-label="Pauza"
          >
            <MSIcon name="pause" size={26} />
          </button>
        )}
        {isPaused && (
          <button
            type="button"
            onClick={recorder.resume}
            className="h-[52px] w-[52px] rounded-full bg-white/10 flex items-center justify-center hover:bg-white/20 transition-colors"
            aria-label="Davom ettirish"
          >
            <MSIcon name="play_arrow" size={26} />
          </button>
        )}

        {live && (
          <button
            type="button"
            onClick={handleStop}
            disabled={finalizing}
            className={cn(
              "h-[74px] w-[74px] rounded-full flex items-center justify-center",
              "bg-[#FB4E6D] shadow-[0_0_0_8px_rgba(251,113,133,.2)] transition-transform",
              "hover:scale-105 disabled:opacity-50 disabled:hover:scale-100"
            )}
            aria-label="To'xtatish"
          >
            <MSIcon name={finalizing ? "hourglass_top" : "stop"} size={32} />
          </button>
        )}

        {isEnded && (
          <button
            type="button"
            onClick={resetForNewSession}
            disabled={documentUploading}
            className="h-[74px] w-[74px] rounded-full bg-[#7C5CFC] shadow-[0_0_0_8px_rgba(124,92,252,.2)] flex items-center justify-center hover:scale-105 transition-transform"
            aria-label="Yangi sessiya"
          >
            <MSIcon name="mic" size={32} />
          </button>
        )}

        {(isIdle || isEnded || isError) && (
          <>
            <input
              ref={documentInputRef}
              type="file"
              className="sr-only"
              accept=".pdf,.docx,.txt,.md,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,text/markdown"
              onChange={(event) => void handleDocumentUpload(event.target.files?.[0])}
            />
            <button
              type="button"
              onClick={() => documentInputRef.current?.click()}
              disabled={documentUploading || creating || finalizing}
              className="h-[52px] w-[52px] rounded-full bg-white/10 flex items-center justify-center hover:bg-white/20 transition-colors disabled:opacity-50"
              aria-label="Yig'ilish bayonnomasini yuklash"
              title="PDF, DOCX, TXT yoki MD yuklash"
            >
              <MSIcon name={documentUploading ? "hourglass_top" : "upload_file"} size={26} />
            </button>
          </>
        )}
      </div>

      {/* source pickers — idle / error only. W5 toggle chips: pick mic,
          system/window audio, or both. Wiring feeds useAudioRecorder. */}
      {(isIdle || isError) && (
        <div className="mt-6">
          <div className="text-[11px] font-bold tracking-[.4px] text-[#9AA6C7] mb-2.5">
            AUDIO MANBASI
          </div>
          <div className="flex items-center justify-center gap-3">
            <SourceChip
              icon="mic"
              label="Mikrofon"
              active={captureMic}
              onClick={() => setCaptureMic((v) => !v)}
            />
            <SourceChip
              icon="desktop_windows"
              label="Tizim / oyna"
              active={captureSystem}
              onClick={() => setCaptureSystem((v) => !v)}
            />
          </div>

          {!captureMic && !captureSystem ? (
            <p className="mt-2.5 text-xs text-[#FF8FA3]">
              Kamida bitta manba tanlang.
            </p>
          ) : (
            <p className="mt-2.5 text-[11px] text-[#6B7290] leading-snug">
              {isTauri()
                ? "Tizim ovozi OS orqali olinadi — ekran ulashish so'ralmaydi."
                : captureSystem
                  ? "Brauzer tizim ovozi uchun oyna/tab ulashishni so'raydi."
                  : "Brauzer mikrofon ruxsatini so'raydi."}
            </p>
          )}
        </div>
      )}

      {(isIdle || isEnded || isError) && (
        <p className="mt-3 text-[11px] text-[#6B7290]">
          Fayl tugmasi orqali PDF, DOCX, TXT yoki MD bayonnoma yuklash mumkin.
        </p>
      )}

      {/* live counters */}
      {live && (
        <div className="mt-5 flex justify-center gap-6 text-[11px] text-[#9AA6C7]">
          <span>
            Bo&apos;laklar:{" "}
            <span className="font-mono font-semibold text-white">
              {recorder.chunkCount}
            </span>
          </span>
          <span>
            Yuklandi:{" "}
            <span className="font-mono font-semibold text-white">
              {uploader.ackedCount}
            </span>
          </span>
        </div>
      )}

      {/* banners */}
      {pendingRemaining !== null && pendingRemaining > 0 && (
        <p className="mt-4 rounded-md bg-amber-500/15 px-3 py-2 text-xs text-amber-200">
          {pendingRemaining} ta bo&apos;lak vaqtida yuklanmadi. Yozuv oxirgi
          muvaffaqiyatli bo&apos;lakkacha saqlandi.
        </p>
      )}
      {(createError || (isError && recorder.errorMessage)) && (
        <p className="mt-4 rounded-md bg-red-500/15 px-3 py-2 text-sm text-red-200">
          {createError ?? recorder.errorMessage}
        </p>
      )}
      {uploader.lastError && (
        <p className="mt-4 rounded-md bg-amber-500/15 px-3 py-2 text-xs text-amber-200">
          Qayta yuklash: {uploader.lastError}
        </p>
      )}
      {live && connectionLost && (
        <p className="mt-4 text-xs text-[#FF8FA3]">
          Aloqa uzildi — yozish davom etmoqda, 2 daqiqadan so&apos;ng avtomatik
          yakunlanadi.
        </p>
      )}
    </div>
  );
}
