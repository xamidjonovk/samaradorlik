/**
 * LiveTranscriptPanel — displays live captions during recording and a summary
 * of AI-extracted tasks when the session finishes.
 *
 * Renders three phases:
 *   recording   — scrolling live text as words appear
 *   processing  — spinner waiting for AI analysis
 *   done        — final transcript + extracted tasks / reports list
 *
 * Projects-u0qb
 */

"use client";

import { useEffect, useRef } from "react";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import type { TranscriptStreamState } from "@/hooks/use-transcript-stream";

interface LiveTranscriptPanelProps {
  state: TranscriptStreamState;
  className?: string;
}

// ---- status badge -----------------------------------------------------------

function StatusBadge({
  status,
}: {
  status: TranscriptStreamState["sessionStatus"];
}) {
  if (status === "idle") return null;

  const map: Record<
    Exclude<TranscriptStreamState["sessionStatus"], "idle">,
    { label: string; variant: "default" | "secondary" | "outline" | "destructive" }
  > = {
    recording: { label: "Live", variant: "destructive" },
    processing: { label: "Processing", variant: "secondary" },
    done: { label: "Done", variant: "default" },
    error: { label: "Error", variant: "destructive" },
  };

  const { label, variant } = map[status] ?? { label: status, variant: "outline" };

  return <Badge variant={variant}>{label}</Badge>;
}

// ---- priority color ---------------------------------------------------------

function priorityColor(priority: string) {
  if (priority === "high") return "text-red-600 dark:text-red-400";
  if (priority === "medium") return "text-yellow-600 dark:text-yellow-400";
  return "text-green-600 dark:text-green-400";
}

// ---- main component ---------------------------------------------------------

export function LiveTranscriptPanel({
  state,
  className,
}: LiveTranscriptPanelProps) {
  const { liveText, finalText, extractedTasks, extractedReports, sessionStatus } =
    state;

  const liveRef = useRef<HTMLDivElement>(null);

  // Auto-scroll the live text box to the bottom as new words arrive.
  useEffect(() => {
    if (liveRef.current) {
      liveRef.current.scrollTop = liveRef.current.scrollHeight;
    }
  }, [liveText]);

  // Nothing to show in idle state.
  if (sessionStatus === "idle") return null;

  return (
    <div
      className={cn(
        "flex flex-col gap-4 rounded-xl border bg-card p-5 shadow-sm",
        className
      )}
    >
      {/* Header */}
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-card-foreground">
          Transcript
        </span>
        <StatusBadge status={sessionStatus} />
      </div>

      {/* Live scrolling text (visible while recording or before final arrives) */}
      {sessionStatus === "recording" && (
        <div
          ref={liveRef}
          className="max-h-40 overflow-y-auto rounded-md bg-muted/50 p-3 text-sm leading-relaxed text-foreground"
          aria-live="polite"
          aria-label="Live transcript"
        >
          {liveText ? (
            liveText
          ) : (
            <span className="text-muted-foreground italic">
              Listening — words will appear here as you speak…
            </span>
          )}
        </div>
      )}

      {/* Processing spinner */}
      {sessionStatus === "processing" && (
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <SpinnerIcon />
          <span>Analysing transcript with AI…</span>
        </div>
      )}

      {/* Final transcript block */}
      {(sessionStatus === "done" || sessionStatus === "processing") &&
        finalText && (
          <details className="rounded-md border" open={sessionStatus !== "done"}>
            <summary className="cursor-pointer px-3 py-2 text-xs font-medium text-muted-foreground select-none">
              Full transcript
            </summary>
            <div className="max-h-40 overflow-y-auto px-3 pb-3 pt-1 text-sm leading-relaxed text-foreground whitespace-pre-wrap">
              {finalText}
            </div>
          </details>
        )}

      {/* AI-extracted tasks */}
      {sessionStatus === "done" && extractedTasks.length > 0 && (
        <div className="flex flex-col gap-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            Extracted tasks ({extractedTasks.length})
          </p>
          <ul className="flex flex-col gap-2">
            {extractedTasks.map((task, i) => (
              <li
                key={i}
                className="rounded-md border bg-background px-3 py-2 text-sm"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="font-medium text-foreground">
                    {task.title}
                  </span>
                  <span
                    className={cn(
                      "shrink-0 text-xs font-semibold",
                      priorityColor(task.priority)
                    )}
                  >
                    {task.priority}
                  </span>
                </div>
                {task.description && (
                  <p className="mt-1 text-xs text-muted-foreground">
                    {task.description}
                  </p>
                )}
                <div className="mt-1 flex flex-wrap gap-3 text-xs text-muted-foreground">
                  {task.assignee_role && (
                    <span>Role: {task.assignee_role}</span>
                  )}
                  {task.deadline && <span>Deadline: {task.deadline}</span>}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* AI-extracted reports */}
      {sessionStatus === "done" && extractedReports.length > 0 && (
        <div className="flex flex-col gap-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            Report requests ({extractedReports.length})
          </p>
          <ul className="flex flex-col gap-2">
            {extractedReports.map((report, i) => (
              <li
                key={i}
                className="rounded-md border bg-background px-3 py-2 text-sm"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="font-medium text-foreground">
                    {report.type}
                  </span>
                  {report.department && (
                    <span className="shrink-0 text-xs text-muted-foreground">
                      {report.department}
                    </span>
                  )}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">
                  {report.summary}
                </p>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Done but nothing extracted */}
      {sessionStatus === "done" &&
        extractedTasks.length === 0 &&
        extractedReports.length === 0 && (
          <p className="text-sm text-muted-foreground">
            No tasks or reports were identified in this recording.
          </p>
        )}
    </div>
  );
}

// ---- inline spinner ---------------------------------------------------------

function SpinnerIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="animate-spin"
      aria-hidden="true"
    >
      <path d="M21 12a9 9 0 1 1-6.219-8.56" />
    </svg>
  );
}
