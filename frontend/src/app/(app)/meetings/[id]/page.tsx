"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { useParams, useRouter } from "next/navigation";
import {
  getSessionTranscript,
  sessionAudioUrl,
  type SessionTranscriptDTO,
  type TranscriptSegmentDTO,
  type WordTimestampDTO,
} from "@/lib/audioApi";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

// Chunk duration in seconds as recorded by the browser (2 s timeslice)
const CHUNK_DURATION_S = 2;

/** Compute the session-relative time for a word/segment time within a chunk. */
function toSessionTime(
  chunkSeq: number | null,
  offsetInChunk: number | null
): number | null {
  if (chunkSeq == null || offsetInChunk == null) return null;
  return chunkSeq * CHUNK_DURATION_S + offsetInChunk;
}

// ---------------------------------------------------------------------------
// WordToken — one word in the transcript, highlighted when playing
// ---------------------------------------------------------------------------

interface WordTokenProps {
  word: string;
  start: number; // session-relative seconds
  end: number;
  currentTime: number;
  onSeek: (t: number) => void;
}

function WordToken({ word, start, end, currentTime, onSeek }: WordTokenProps) {
  const active = currentTime >= start && currentTime < end;
  return (
    <span
      className={cn(
        "cursor-pointer rounded px-0.5 transition-colors duration-100 hover:bg-primary/20",
        active && "bg-primary/30 text-primary font-semibold"
      )}
      onClick={() => onSeek(start)}
      title={`${start.toFixed(2)}s`}
    >
      {word}
    </span>
  );
}

// ---------------------------------------------------------------------------
// SegmentRow — one transcript segment (chunk), word-level or plain
// ---------------------------------------------------------------------------

interface SegmentRowProps {
  segment: TranscriptSegmentDTO;
  currentTime: number;
  onSeek: (t: number) => void;
}

function SegmentRow({ segment, currentTime, onSeek }: SegmentRowProps) {
  const segStart = toSessionTime(segment.chunk_sequence, segment.start_time);
  const segEnd = toSessionTime(segment.chunk_sequence, segment.end_time);

  // Is this segment "active" at the current playback position?
  const segActive =
    segStart != null &&
    segEnd != null &&
    currentTime >= segStart &&
    currentTime < segEnd;

  const handleSegmentClick = () => {
    if (segStart != null) onSeek(segStart);
  };

  return (
    <div
      className={cn(
        "rounded-lg p-3 text-sm transition-colors",
        segActive
          ? "bg-primary/10 border border-primary/30"
          : "hover:bg-muted/50 cursor-pointer"
      )}
      onClick={segment.word_timestamps ? undefined : handleSegmentClick}
    >
      {/* Timing badge */}
      {segStart != null && (
        <span
          className="mr-2 text-xs font-mono text-muted-foreground select-none cursor-pointer"
          onClick={handleSegmentClick}
        >
          {formatTime(segStart)}
        </span>
      )}

      {/* Word-level or segment-level rendering */}
      {segment.word_timestamps && segment.word_timestamps.length > 0 ? (
        <span>
          {(segment.word_timestamps as WordTimestampDTO[]).map((w, i) => {
            const wStart = toSessionTime(segment.chunk_sequence, w.start);
            const wEnd = toSessionTime(segment.chunk_sequence, w.end);
            if (wStart == null || wEnd == null) {
              return <span key={i}>{w.word} </span>;
            }
            return (
              <WordToken
                key={i}
                word={w.word}
                start={wStart}
                end={wEnd}
                currentTime={currentTime}
                onSeek={onSeek}
              />
            );
          })}
        </span>
      ) : (
        <span className={cn(segActive && "text-primary")}>{segment.text}</span>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// formatTime helper
// ---------------------------------------------------------------------------

function formatTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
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

  const [transcript, setTranscript] = useState<SessionTranscriptDTO | null>(null);
  const [transcriptError, setTranscriptError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // Scroll active segment into view
  const activeSegmentRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    activeSegmentRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [currentTime]);

  // Load transcript on mount
  useEffect(() => {
    if (!sessionId) return;
    setLoading(true);
    getSessionTranscript(sessionId, false)
      .then(setTranscript)
      .catch((e) => setTranscriptError(String(e)))
      .finally(() => setLoading(false));
  }, [sessionId]);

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

  const handleSeek = useCallback((t: number) => {
    const el = audioRef.current;
    if (!el) return;
    el.currentTime = t;
    if (!isPlaying) void el.play();
  }, [isPlaying]);

  const togglePlay = useCallback(() => {
    const el = audioRef.current;
    if (!el) return;
    if (isPlaying) {
      el.pause();
    } else {
      void el.play();
    }
  }, [isPlaying]);

  const audioSrc = sessionId ? sessionAudioUrl(sessionId) : undefined;

  // Determine active segment index for scroll ref
  const activeSegIdx =
    transcript?.segments.findIndex((seg) => {
      const s = toSessionTime(seg.chunk_sequence, seg.start_time);
      const e = toSessionTime(seg.chunk_sequence, seg.end_time);
      return s != null && e != null && currentTime >= s && currentTime < e;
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
            {formatTime(currentTime)}{" "}
            {duration > 0 && <> / {formatTime(duration)}</>}
          </span>
        </div>

        <p className="text-xs text-muted-foreground">
          Transkripsiya qatorini bosing — audio o'sha joyga o'tadi.
        </p>
      </div>

      {/* Transcript panel */}
      <div className="rounded-xl border bg-card shadow-sm">
        <div className="flex items-center justify-between px-4 py-3 border-b">
          <span className="font-medium text-sm">Transkripsiya</span>
          {transcript && (
            <Badge variant="secondary">
              {transcript.segments.length} segment
            </Badge>
          )}
        </div>

        <div className="p-3 max-h-[60vh] overflow-y-auto flex flex-col gap-1">
          {loading && (
            <p className="text-sm text-muted-foreground p-4 text-center">
              Yuklanmoqda…
            </p>
          )}

          {!loading && transcriptError && (
            <p className="text-sm text-destructive p-4 text-center">
              Transkripsiya topilmadi: {transcriptError}
            </p>
          )}

          {!loading && !transcriptError && transcript?.segments.length === 0 && (
            <p className="text-sm text-muted-foreground p-4 text-center">
              Transkripsiya hali tayyor emas. Qayta ishlov tugaganidan so'ng
              sahifani yangilang.
            </p>
          )}

          {!loading &&
            transcript?.segments.map((seg, idx) => (
              <div
                key={seg.id}
                ref={idx === activeSegIdx ? activeSegmentRef : undefined}
              >
                <SegmentRow
                  segment={seg}
                  currentTime={currentTime}
                  onSeek={handleSeek}
                />
              </div>
            ))}
        </div>
      </div>
    </div>
  );
}
