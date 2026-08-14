"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  downloadSessionAudio,
  getSessionUtterances,
  retryFinalize,
  sessionAudioUrl,
  TranscriptError,
  type SessionUtterancesDTO,
  type UtteranceDTO,
} from "@/lib/audioApi";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { AiTaskReviewPanel } from "@/components/AiTaskReviewPanel";
import { cn } from "@/lib/utils";

// ---------------------------------------------------------------------------
// formatTime helper
// ---------------------------------------------------------------------------

function formatTime(ms: number): string {
  const totalSeconds = Math.floor(ms / 1000);
  const m = Math.floor(totalSeconds / 60);
  const s = totalSeconds % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
}

// Map a transcript HTTP status (+ error_reason embedded in `detail` for 422)
// → friendly Uzbek message + optional hint + whether a retry button makes
// sense. 425 = still processing, 422 = transcription failed permanently
// (audio_sessions.error_reason drives the sub-cases below), 404 = no
// transcript stored, other = generic.
//
// `detail` for 422 has the shape "Transcription failed: {error_reason}" —
// see backend/app/domains/audio/api.py::get_session_utterances. error_reason
// codes come from finalize.py / gemini_client.py (see docs/Audio System —
// Gemini Migration.md § "Error reason codes").
function transcriptMessage(
  status: number | null,
  detail: string
): { title: string; hint?: string; tone: "info" | "error"; canRetry: boolean } {
  if (status === 425) {
    return {
      title: "Transkripsiya hali tayyor emas.",
      hint: "AI tahlil davom etmoqda — bir oz kuting va sahifani yangilang.",
      tone: "info",
      canRetry: false,
    };
  }
  if (status === 422) {
    if (detail.includes("no chunks in MinIO")) {
      return {
        title: "Audio yozuvi saqlanmadi.",
        hint:
          "Yozuv juda qisqa bo'lgan yoki tarmoq uzilishi tufayli audio qismlar serverga yetib bormagan. Qayta urinib ko'ring yoki yangi yozuv boshlang.",
        tone: "error",
        canRetry: true,
      };
    }
    if (detail.includes("gemini_blocked_")) {
      return {
        title: "Transkripsiya AI tomonidan bloklandi.",
        hint:
          "Google Gemini ushbu audioni xavfsizlik siyosati asosida qayta ishlamadi. Qayta urinib ko'ring; takrorlansa, texnik xizmatga murojaat qiling.",
        tone: "error",
        canRetry: true,
      };
    }
    if (detail.includes("gemini_empty_response")) {
      return {
        title: "Ovoz aniqlanmadi.",
        hint:
          "Yozuvda tushunarli nutq topilmadi (jimlik yoki juda past ovoz). Mikrofon yoqilganini yoki tab audiosi ulashilganini tekshirib, qayta yozib ko'ring.",
        tone: "error",
        canRetry: true,
      };
    }
    if (detail.includes("audio_too_short")) {
      return {
        title: "Yozuv juda qisqa.",
        hint: "Kamida 5 soniyalik nutq kerak. Qayta yozib ko'ring.",
        tone: "error",
        canRetry: false,
      };
    }
    if (detail.includes("ffmpeg")) {
      return {
        title: "Audio qayta ishlashda texnik xatolik.",
        hint: "Server tomonidagi audio konvertatsiyasi muvaffaqiyatsiz tugadi. Qayta urinib ko'ring.",
        tone: "error",
        canRetry: true,
      };
    }
    return {
      title: "Transkripsiya muvaffaqiyatsiz tugadi.",
      hint: detail || undefined,
      tone: "error",
      canRetry: true,
    };
  }
  if (status === 404) {
    return {
      title: "Transkripsiya topilmadi.",
      hint: "Bu sessiya uchun saqlangan transkripsiya yo'q.",
      tone: "error",
      canRetry: false,
    };
  }
  return {
    title: "Transkripsiyani yuklab bo'lmadi.",
    hint: detail || undefined,
    tone: "error",
    canRetry: false,
  };
}

// ---------------------------------------------------------------------------
// UtteranceRow — one diarized speaker turn
// ---------------------------------------------------------------------------

interface UtteranceRowProps {
  utterance: UtteranceDTO;
  currentTime: number; // seconds
  onSeek: (t: number) => void;
}

function UtteranceRow({ utterance, currentTime, onSeek }: UtteranceRowProps) {
  const startSec = utterance.start_ms / 1000;
  const endSec = utterance.end_ms / 1000;
  const active = currentTime >= startSec && currentTime < endSec;

  return (
    <div
      className={cn(
        "rounded-lg p-3 text-sm transition-colors cursor-pointer",
        active
          ? "bg-primary/10 border border-primary/30"
          : "hover:bg-muted/50"
      )}
      onClick={() => onSeek(startSec)}
    >
      <div className="flex items-center gap-2 mb-1">
        <span className="font-medium text-xs text-muted-foreground select-none">
          {formatTime(utterance.start_ms)}
        </span>
        <Badge variant="outline" className="text-xs py-0 px-1.5">
          {utterance.speaker_name ?? utterance.speaker_id}
        </Badge>
      </div>
      <span className={cn(active && "text-primary")}>{utterance.text}</span>
    </div>
  );
}

// ---------------------------------------------------------------------------
// SessionPlaybackPage
// ---------------------------------------------------------------------------

export default function SessionPlaybackPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const sessionId = params.id;

  const audioRef = useRef<HTMLAudioElement>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [audioError, setAudioError] = useState<string | null>(null);

  const [transcript, setTranscript] = useState<SessionUtterancesDTO | null>(null);
  const [transcriptError, setTranscriptError] = useState<string | null>(null);
  const [transcriptStatus, setTranscriptStatus] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [retryError, setRetryError] = useState<string | null>(null);

  // Scroll active utterance into view
  const activeUtteranceRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    activeUtteranceRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [currentTime]);

  // Load (or re-load) utterances. Exposed so the error state can retry.
  const loadTranscript = useCallback(() => {
    if (!sessionId) return;
    setLoading(true);
    setTranscriptError(null);
    setTranscriptStatus(null);
    getSessionUtterances(sessionId)
      .then(setTranscript)
      .catch((e) => {
        if (e instanceof TranscriptError) {
          setTranscriptStatus(e.status);
          setTranscriptError(e.detail || e.message);
        } else {
          setTranscriptError(String(e));
        }
      })
      .finally(() => setLoading(false));
  }, [sessionId]);

  useEffect(() => {
    loadTranscript();
  }, [loadTranscript]);

  // Re-trigger finalize for an ERROR session (backend:
  // POST /sessions/{id}/retry-finalize — resets status to PROCESSING and
  // re-publishes the finalize signal so finalize-worker picks it up again).
  // Only shown when transcriptMessage() judges the failure retryable (e.g.
  // gemini_empty_response, no-chunks, ffmpeg failure — NOT audio_too_short,
  // which will just fail again with the same audio).
  const handleRetryFinalize = useCallback(async () => {
    if (!sessionId || retrying) return;
    setRetryError(null);
    setRetrying(true);
    try {
      await retryFinalize(sessionId);
      // Session is now PROCESSING again server-side — reflect that
      // immediately instead of waiting for a manual refresh, then let
      // loadTranscript's own polling/refresh path take over from here.
      setTranscriptStatus(425);
      setTranscriptError("processing");
    } catch (e) {
      if (e instanceof TranscriptError) {
        setRetryError(e.detail || e.message);
      } else {
        setRetryError(String(e));
      }
    } finally {
      setRetrying(false);
    }
  }, [sessionId, retrying]);

  // Audio element event listeners
  useEffect(() => {
    const el = audioRef.current;
    if (!el) return;

    const onTimeUpdate = () => setCurrentTime(el.currentTime);
    const onDurationChange = () => setDuration(el.duration || 0);
    const onPlay = () => setIsPlaying(true);
    const onPause = () => setIsPlaying(false);
    const onEnded = () => setIsPlaying(false);
    const onError = () =>
      setAudioError("Audio stream unavailable — chunks may still be processing.");

    el.addEventListener("timeupdate", onTimeUpdate);
    el.addEventListener("durationchange", onDurationChange);
    el.addEventListener("play", onPlay);
    el.addEventListener("pause", onPause);
    el.addEventListener("ended", onEnded);
    el.addEventListener("error", onError);
    return () => {
      el.removeEventListener("timeupdate", onTimeUpdate);
      el.removeEventListener("durationchange", onDurationChange);
      el.removeEventListener("play", onPlay);
      el.removeEventListener("pause", onPause);
      el.removeEventListener("ended", onEnded);
      el.removeEventListener("error", onError);
    };
  }, []);

  const handleSeek = useCallback(
    (t: number) => {
      const el = audioRef.current;
      if (!el) return;
      el.currentTime = t;
      if (!isPlaying) void el.play();
    },
    [isPlaying]
  );

  const togglePlay = useCallback(() => {
    const el = audioRef.current;
    if (!el) return;
    if (isPlaying) {
      el.pause();
    } else {
      void el.play();
    }
  }, [isPlaying]);

  const handleDownload = useCallback(async () => {
    if (!sessionId || downloading) return;
    setDownloadError(null);
    setDownloading(true);
    try {
      await downloadSessionAudio(sessionId);
    } catch (e) {
      const msg = String(e);
      if (msg.includes(" 403 ")) {
        setDownloadError("Yuklab olishga ruxsat yo'q");
      } else if (msg.includes(" 204 ") || msg.includes(" 404 ")) {
        setDownloadError("Audio fayl topilmadi");
      } else {
        setDownloadError("Yuklab olishda xatolik");
      }
    } finally {
      setDownloading(false);
    }
  }, [sessionId, downloading]);

  const audioSrc = sessionId ? sessionAudioUrl(sessionId) : undefined;

  // Determine active utterance index for scroll ref
  const activeIdx =
    transcript?.utterances.findIndex((u) => {
      const s = u.start_ms / 1000;
      const e = u.end_ms / 1000;
      return currentTime >= s && currentTime < e;
    }) ?? -1;

  return (
    <div className="mx-auto w-full max-w-3xl p-4 md:p-6 flex flex-col gap-6">
      {/* Header */}
      <div className="flex items-center gap-3">
        <Button variant="ghost" size="sm" onClick={() => router.push("/meetings")}>
          ← Orqaga
        </Button>
        <h1 className="text-lg font-semibold truncate">Sessiya yozuvi</h1>
        <span className="ml-auto font-mono text-xs text-muted-foreground">
          {sessionId?.slice(0, 8)}
        </span>
      </div>

      {/* Audio player */}
      <div className="rounded-xl border bg-card p-4 shadow-sm flex flex-col gap-3">
        <audio
          ref={audioRef}
          src={audioSrc}
          preload="metadata"
          className="hidden"
        />

        {audioError && (
          <p className="text-sm text-destructive rounded-md bg-destructive/10 px-3 py-2">
            {audioError}
          </p>
        )}

        {downloadError && (
          <p className="text-sm text-destructive rounded-md bg-destructive/10 px-3 py-2">
            {downloadError}
          </p>
        )}

        {/* Progress bar */}
        <div className="flex items-center gap-3">
          <Button
            variant="outline"
            size="sm"
            onClick={togglePlay}
            disabled={!!audioError}
            className="min-w-[70px]"
          >
            {isPlaying ? "Pause" : "Play"}
          </Button>
          <input
            type="range"
            min={0}
            max={duration || 100}
            step={0.1}
            value={currentTime}
            onChange={(e) => handleSeek(Number(e.target.value))}
            className="flex-1 accent-primary"
            disabled={!!audioError || duration === 0}
          />
          <span className="font-mono text-xs text-muted-foreground w-20 text-right">
            {formatTime(currentTime * 1000)}{" "}
            {duration > 0 && <> / {formatTime(duration * 1000)}</>}
          </span>
        </div>

        <div className="flex items-center justify-between">
          <p className="text-xs text-muted-foreground">
            Transkripsiya qatorini bosing — audio o'sha joyga o'tadi.
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void handleDownload()}
            loading={downloading}
            disabled={!!audioError}
          >
            {downloading ? "Yuklanmoqda…" : "Yuklab olish"}
          </Button>
        </div>
      </div>

      {/* Transcript panel */}
      <div className="rounded-xl border bg-card shadow-sm">
        <div className="flex items-center justify-between px-4 py-3 border-b">
          <span className="font-medium text-sm">Transkripsiya</span>
          {transcript && (
            <div className="flex items-center gap-2">
              {transcript.model_name && (
                <Badge variant="outline" className="text-xs">
                  {transcript.model_name}
                </Badge>
              )}
              <Badge variant="secondary">
                {transcript.utterances.length} segment
              </Badge>
            </div>
          )}
        </div>

        <div className="p-3 max-h-[60vh] overflow-y-auto flex flex-col gap-1">
          {loading && (
            <p className="text-sm text-muted-foreground p-4 text-center">
              Yuklanmoqda…
            </p>
          )}

          {!loading && transcriptError && (() => {
            const msg = transcriptMessage(transcriptStatus, transcriptError);
            return (
              <div className="p-6 flex flex-col items-center text-center gap-2">
                <span
                  className="font-[Material_Symbols_Rounded] text-[40px] leading-none"
                  style={{
                    fontFamily: "'Material Symbols Rounded'",
                    color: msg.tone === "info" ? "#396AFF" : "#BE123C",
                  }}
                >
                  {transcriptStatus === 425 ? "hourglass_top" : "mic_off"}
                </span>
                <p
                  className={cn(
                    "text-sm font-semibold",
                    msg.tone === "info" ? "text-[#396AFF]" : "text-destructive"
                  )}
                >
                  {msg.title}
                </p>
                {msg.hint && (
                  <p className="text-xs text-muted-foreground max-w-sm">
                    {msg.hint}
                  </p>
                )}
                {retryError && (
                  <p className="text-xs text-destructive max-w-sm">
                    Qayta urinish muvaffaqiyatsiz: {retryError}
                  </p>
                )}
                <div className="flex gap-2 mt-2">
                  {transcriptStatus === 425 ? (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={loadTranscript}
                    >
                      Yangilash
                    </Button>
                  ) : msg.canRetry ? (
                    <Button
                      size="sm"
                      variant="default"
                      loading={retrying}
                      onClick={() => void handleRetryFinalize()}
                    >
                      {retrying ? "Qayta ishlanmoqda…" : "Qayta urinish"}
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={loadTranscript}
                    >
                      Yangilash
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => router.push("/meetings")}
                  >
                    Yig&apos;ilishlarga qaytish
                  </Button>
                </div>
              </div>
            );
          })()}

          {!loading && !transcriptError && transcript?.utterances.length === 0 && (
            <p className="text-sm text-muted-foreground p-4 text-center">
              Transkripsiya hali tayyor emas. Qayta ishlov tugaganidan so'ng
              sahifani yangilang.
            </p>
          )}

          {!loading &&
            transcript?.utterances.map((utt, idx) => (
              <div
                key={utt.idx}
                ref={idx === activeIdx ? activeUtteranceRef : undefined}
              >
                <UtteranceRow
                  utterance={utt}
                  currentTime={currentTime}
                  onSeek={handleSeek}
                />
              </div>
            ))}
        </div>
      </div>

      <AiTaskReviewPanel sessionId={sessionId} />
    </div>
  );
}
