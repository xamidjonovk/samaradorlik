/**
 * useTranscriptStream — subscribes to WebSocket audio transcript events for
 * a given session.
 *
 * Listens for:
 *   audio.transcripts.partial  — emitted per transcribed chunk while recording
 *   audio.transcripts.final    — emitted when all partials are merged
 *   ai.task.commands           — emitted when AI extracts tasks from the transcript
 *
 * Projects-u0qb
 */

"use client";

import { useEffect, useRef, useState } from "react";
import { wsClient } from "@/lib/ws";
import type {
  AudioTranscriptPartialData,
  AudioTranscriptFinalData,
  AiTaskCommandsData,
  AudioSessionStatus,
  ExtractedTask,
  ExtractedReport,
} from "@hokimiyat/shared/types";

export interface PartialChunk {
  sequence: number;
  text: string;
  transcriptId: string;
}

export interface TranscriptStreamState {
  /** Ordered partial chunks received so far. */
  partials: PartialChunk[];
  /** Concatenated text of all partial chunks (live preview). */
  liveText: string;
  /** Final merged transcript text — set when the session ends. */
  finalText: string | null;
  /** AI-extracted tasks from the final transcript. */
  extractedTasks: ExtractedTask[];
  /** AI-extracted reports from the final transcript. */
  extractedReports: ExtractedReport[];
  /** Session progress state as observed from WS events. */
  sessionStatus: AudioSessionStatus | "idle";
}

const INITIAL_STATE: TranscriptStreamState = {
  partials: [],
  liveText: "",
  finalText: null,
  extractedTasks: [],
  extractedReports: [],
  sessionStatus: "idle",
};

/**
 * Subscribe to live transcript events for the given session.
 *
 * @param sessionId - UUID of the active audio session. Pass null/undefined
 *   when no session is active — the hook will return idle state.
 */
export function useTranscriptStream(
  sessionId: string | null | undefined
): TranscriptStreamState {
  const [state, setState] = useState<TranscriptStreamState>(INITIAL_STATE);
  // Track the last sessionId so we can reset state when it rotates.
  const lastSessionId = useRef<string | null | undefined>(null);

  useEffect(() => {
    // Reset to idle whenever the session rotates.
    if (sessionId !== lastSessionId.current) {
      lastSessionId.current = sessionId;
      setState(INITIAL_STATE);
    }

    if (!sessionId) return;

    // ---- audio.transcripts.partial ----
    const offPartial = wsClient.on(
      "audio.transcripts.partial",
      (event) => {
        const d = event.data as unknown as AudioTranscriptPartialData;
        if (d.session_id !== sessionId) return;

        setState((prev) => {
          // Deduplicate by sequence number.
          if (prev.partials.some((p) => p.sequence === d.sequence)) return prev;

          const updated = [
            ...prev.partials,
            {
              sequence: d.sequence,
              text: d.text,
              transcriptId: d.transcript_id,
            },
          ].sort((a, b) => a.sequence - b.sequence);

          return {
            ...prev,
            partials: updated,
            liveText: updated.map((p) => p.text.trim()).join(" "),
            sessionStatus: "recording",
          };
        });
      }
    );

    // ---- audio.transcripts.final ----
    const offFinal = wsClient.on(
      "audio.transcripts.final",
      (event) => {
        const d = event.data as unknown as AudioTranscriptFinalData;
        if (d.session_id !== sessionId) return;

        setState((prev) => ({
          ...prev,
          finalText: d.text,
          sessionStatus: "processing",
        }));
      }
    );

    // ---- ai.task.commands ----
    const offAi = wsClient.on(
      "ai.task.commands",
      (event) => {
        const d = event.data as unknown as AiTaskCommandsData;
        if (d.session_id !== sessionId) return;

        setState((prev) => ({
          ...prev,
          extractedTasks: d.tasks ?? [],
          extractedReports: d.reports ?? [],
          sessionStatus: "done",
        }));
      }
    );

    return () => {
      offPartial();
      offFinal();
      offAi();
    };
  }, [sessionId]);

  return state;
}
