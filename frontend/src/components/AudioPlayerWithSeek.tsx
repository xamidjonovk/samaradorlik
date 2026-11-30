/**
 * AudioPlayerWithSeek — wraps <audio> and exposes seekToMs(ms) for the
 * reviewer UI. Uses the Range-aware /audio-stream endpoint.
 *
 * Projects: projects-vvw4
 */
"use client";

import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { Button } from "@/components/ui/button";

export interface AudioPlayerHandle {
  /** Seek to a position given in milliseconds relative to audio start. */
  seekToMs: (ms: number) => void;
  /** Pause playback. */
  pause: () => void;
  /** Resume/start playback. */
  play: () => void;
}

interface AudioPlayerWithSeekProps {
  /** Session ID — used to build the audio-stream URL. */
  sessionId: string;
  /** Optional: auto-pause at this position (ms) after a segment play. */
  segmentEndMs?: number | null;
  className?: string;
}

export const AudioPlayerWithSeek = forwardRef<AudioPlayerHandle, AudioPlayerWithSeekProps>(
  ({ sessionId, segmentEndMs, className }, ref) => {
    const audioRef = useRef<HTMLAudioElement>(null);
    const segmentEndRef = useRef<number | null>(segmentEndMs ?? null);
    const [isPlaying, setIsPlaying] = useState(false);
    const [currentTime, setCurrentTime] = useState(0);
    const [duration, setDuration] = useState(0);
    const [error, setError] = useState<string | null>(null);

    // Keep segmentEndRef in sync
    useEffect(() => {
      segmentEndRef.current = segmentEndMs ?? null;
    }, [segmentEndMs]);

    useImperativeHandle(ref, () => ({
      seekToMs(ms: number) {
        const audio = audioRef.current;
        if (!audio) return;
        const secs = ms / 1000;
        audio.currentTime = secs;
        audio.play().catch(() => {});
      },
      pause() {
        audioRef.current?.pause();
      },
      play() {
        audioRef.current?.play().catch(() => {});
      },
    }));

    const src = `/api/v1/audio/sessions/${sessionId}/audio-stream`;

    function handleTimeUpdate() {
      const audio = audioRef.current;
      if (!audio) return;
      setCurrentTime(audio.currentTime);
      // Auto-pause at segment end if set
      if (
        segmentEndRef.current !== null &&
        audio.currentTime >= segmentEndRef.current / 1000
      ) {
        audio.pause();
        segmentEndRef.current = null; // reset after auto-pause
      }
    }

    function handleLoadedMetadata() {
      setDuration(audioRef.current?.duration ?? 0);
    }

    function handlePlay() {
      setIsPlaying(true);
    }

    function handlePause() {
      setIsPlaying(false);
    }

    function handleError() {
      setError("Audio yuklab bo'lmadi");
    }

    function formatTime(secs: number) {
      const m = Math.floor(secs / 60);
      const s = Math.floor(secs % 60);
      return `${m}:${s.toString().padStart(2, "0")}`;
    }

    function handleSeekInput(e: React.ChangeEvent<HTMLInputElement>) {
      const audio = audioRef.current;
      if (!audio) return;
      audio.currentTime = parseFloat(e.target.value);
    }

    return (
      <div className={`flex flex-col gap-2 ${className ?? ""}`}>
        {/* Hidden audio element with Range-aware src */}
        <audio
          ref={audioRef}
          src={src}
          preload="metadata"
          onTimeUpdate={handleTimeUpdate}
          onLoadedMetadata={handleLoadedMetadata}
          onPlay={handlePlay}
          onPause={handlePause}
          onError={handleError}
        />

        {error && (
          <p className="text-xs text-destructive">{error}</p>
        )}

        {/* Controls */}
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              const audio = audioRef.current;
              if (!audio) return;
              isPlaying ? audio.pause() : audio.play().catch(() => {});
            }}
          >
            {isPlaying ? "Pauza" : "▶ Ijro"}
          </Button>

          <span className="text-xs tabular-nums text-muted-foreground min-w-[80px]">
            {formatTime(currentTime)} / {formatTime(duration)}
          </span>
        </div>

        {/* Seek bar */}
        <input
          type="range"
          min={0}
          max={duration || 1}
          step={0.1}
          value={currentTime}
          onChange={handleSeekInput}
          className="w-full accent-primary cursor-pointer"
        />
      </div>
    );
  }
);

AudioPlayerWithSeek.displayName = "AudioPlayerWithSeek";
