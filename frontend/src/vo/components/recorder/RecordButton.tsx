"use client";

import { Mic, Square, Pause, Play } from "lucide-react";
import { cn } from "@vo/lib/cn";
import type { RecorderState } from "@vo/lib/types";

interface RecordButtonProps {
  state: RecorderState;
  onStart: () => void;
  onStop: () => void;
  onPause: () => void;
  onResume: () => void;
}

export function RecordButton({
  state,
  onStart,
  onStop,
  onPause,
  onResume,
}: RecordButtonProps) {
  const isIdle = state === "idle";
  const isRecording = state === "recording";
  const isPaused = state === "paused";
  const isActive = isRecording || isPaused;
  const isDisabled = ["uploading", "processing", "done"].includes(state);

  function handleClick() {
    if (isIdle) onStart();
    else if (isRecording) onStop();
    else if (isPaused) onStop();
  }

  function handlePauseResume(e: React.MouseEvent) {
    e.stopPropagation();
    if (isRecording) onPause();
    else if (isPaused) onResume();
  }

  const ariaLabel = isIdle
    ? "Yozishni boshlash"
    : isRecording
    ? "Yozishni to'xtatish"
    : isPaused
    ? "Yozishni to'xtatish"
    : "Yozish";

  return (
    <div className="flex flex-col items-center gap-6">
      {/* Main record/stop button */}
      <div className="relative flex items-center justify-center">
        {/* Pulsing rings — only shown when recording */}
        {isRecording && (
          <>
            <span
              className="absolute inset-0 rounded-full bg-red-500/30 animate-pulse-ring"
              aria-hidden="true"
            />
            <span
              className="absolute inset-0 rounded-full bg-red-500/20 animate-pulse-ring-delay"
              aria-hidden="true"
            />
          </>
        )}

        <button
          onClick={handleClick}
          disabled={isDisabled}
          aria-label={ariaLabel}
          className={cn(
            // Base: 160px circle (140px on mobile)
            "relative w-36 h-36 sm:w-40 sm:h-40 rounded-full",
            "flex items-center justify-center",
            "transition-all duration-200 ease-out",
            "focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-offset-4",
            "disabled:opacity-50 disabled:cursor-not-allowed",
            {
              // Idle: deep blue
              "bg-primary-800 hover:bg-primary-700 hover:scale-105 shadow-xl focus-visible:ring-primary-800/30":
                isIdle,
              // Recording: red with strong shadow
              "bg-red-600 hover:bg-red-700 shadow-2xl shadow-red-500/40 focus-visible:ring-red-500/30":
                isRecording,
              // Paused: amber
              "bg-amber-500 hover:bg-amber-600 shadow-xl shadow-amber-500/30 focus-visible:ring-amber-500/30":
                isPaused,
              // Processing states
              "bg-zinc-400 cursor-not-allowed": isDisabled,
            }
          )}
        >
          {isIdle && (
            <Mic className="h-16 w-16 sm:h-20 sm:w-20 text-white" aria-hidden="true" />
          )}
          {isRecording && (
            <Square className="h-14 w-14 sm:h-16 sm:w-16 text-white fill-white" aria-hidden="true" />
          )}
          {isPaused && (
            <Square className="h-14 w-14 sm:h-16 sm:w-16 text-white fill-white" aria-hidden="true" />
          )}
        </button>
      </div>

      {/* Pause/Resume secondary button — only while active */}
      {isActive && (
        <button
          onClick={handlePauseResume}
          aria-label={isRecording ? "Yozishni pauza qilish" : "Yozishni davom ettirish"}
          className={cn(
            "flex items-center gap-2 px-4 py-2 rounded-full text-sm font-medium",
            "border transition-all duration-150",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-800",
            isRecording
              ? "border-amber-300 text-amber-700 hover:bg-amber-50 dark:border-amber-700 dark:text-amber-400 dark:hover:bg-amber-950"
              : "border-emerald-300 text-emerald-700 hover:bg-emerald-50 dark:border-emerald-700 dark:text-emerald-400 dark:hover:bg-emerald-950"
          )}
        >
          {isRecording ? (
            <>
              <Pause className="h-4 w-4" aria-hidden="true" />
              Pauza
            </>
          ) : (
            <>
              <Play className="h-4 w-4" aria-hidden="true" />
              Davom ettirish
            </>
          )}
        </button>
      )}

      {/* Status text */}
      <div
        aria-live="polite"
        className="min-h-6 text-center"
      >
        {isIdle && (
          <p className="text-sm text-muted-foreground">
            Yozishni boshlash uchun tugmani bosing
          </p>
        )}
        {isRecording && (
          <p className="text-sm font-medium text-red-600 dark:text-red-400 flex items-center gap-1">
            Yozish boshlandi
            <span aria-hidden="true">
              <span className="dot-1">.</span>
              <span className="dot-2">.</span>
              <span className="dot-3">.</span>
            </span>
          </p>
        )}
        {isPaused && (
          <p className="text-sm font-medium text-amber-600 dark:text-amber-400">
            Pauza — davom ettirish yoki to'xtatish
          </p>
        )}
      </div>
    </div>
  );
}
