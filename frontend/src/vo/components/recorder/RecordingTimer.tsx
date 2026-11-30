"use client";

import { formatDuration } from "@vo/lib/format";

interface RecordingTimerProps {
  seconds: number;
  isPaused?: boolean;
}

export function RecordingTimer({ seconds, isPaused = false }: RecordingTimerProps) {
  return (
    <div
      aria-label={`Yozish vaqti: ${formatDuration(seconds)}`}
      aria-live="off"
      className="text-center"
    >
      <span
        className={`font-mono text-3xl sm:text-4xl font-bold tabular-nums tracking-wider ${
          isPaused
            ? "text-amber-500"
            : "text-red-600 dark:text-red-400"
        }`}
      >
        {formatDuration(seconds)}
      </span>
      {isPaused && (
        <p className="text-xs text-muted-foreground mt-1">Pauza qilingan</p>
      )}
    </div>
  );
}
