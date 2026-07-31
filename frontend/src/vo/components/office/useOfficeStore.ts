"use client";
import { create } from "zustand";
import { RecorderService } from "@vo/lib/recorder";
import {
  createAudioSession,
  createDocumentSession,
  createChatSession,
  pollSession,
} from "@vo/lib/api";
import type { Session, SessionStatus } from "@vo/lib/types";
import type { AgentId, ScriptedMessage } from "./agentChat";
import {
  onRecordingStart,
  onUploading,
  onTranscribing,
  onSummarizing,
  onDone,
  onError,
  onUserMessage,
} from "./agentChat";

export type OfficeStage =
  | "idle"
  | "recording"
  | "uploading"
  | "transcribing"
  | "summarizing"
  | "done"
  | "error";

export interface LogEntry {
  id: string;
  time: string;
  message: string;
  type: "info" | "processing" | "success" | "error" | "output";
}

/** Flip any still-spinning "processing" logs to a settled type — called when the
 *  flow reaches a terminal state so no entry keeps spinning after completion. */
function settleLogs(logs: LogEntry[], settled: LogEntry["type"]): LogEntry[] {
  return logs.map((l) => (l.type === "processing" ? { ...l, type: settled } : l));
}

function makeLog(message: string, type: LogEntry["type"]): LogEntry {
  return {
    id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
    time: new Date().toLocaleTimeString("uz-UZ", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    }),
    message,
    type,
  };
}

export interface ChatMessage {
  id: string;
  agentId: AgentId;
  text: string;
  time: string;
  replyTo?: string;
  replyToAgentId?: AgentId;
  replyToText?: string;
}

interface OfficeStore {
  stage: OfficeStage;
  elapsedSeconds: number;
  /** The completed Session returned by the backend */
  session: Session | null;
  logs: LogEntry[];
  chatMessages: ChatMessage[];
  typingAgents: AgentId[];
  errorMessage: string | null;
  // actions
  startRecording: () => Promise<void>;
  stopRecording: () => Promise<void>;
  startPdfUpload: (file: File) => Promise<void>;
  sendChatMessage: (text: string) => Promise<void>;
  sendUserChatMessage: (text: string) => void;
  reset: () => void;
  // internal helpers (chat)
  _playScript: (script: ScriptedMessage[]) => void;
  /** Poll a just-created session to completion, driving stage + logs live. */
  _pollToDone: (sessionId: string) => Promise<void>;
  // internal refs (not reactive)
  _recorderRef: RecorderService | null;
  _timerRef: ReturnType<typeof setInterval> | null;
}

function nowTime() {
  return new Date().toLocaleTimeString("uz-UZ", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function makeMsg(
  agentId: AgentId,
  text: string,
  replyTo?: ChatMessage
): ChatMessage {
  return {
    id: `${Date.now()}-${Math.random().toString(36).slice(2)}`,
    agentId,
    text,
    time: nowTime(),
    replyTo: replyTo?.id,
    replyToAgentId: replyTo?.agentId,
    replyToText: replyTo?.text,
  };
}

/** Stagger-play backend session messages into the agentogram chat (~700ms apart). */
function playSessionMessages(
  messages: Session["messages"],
  addMessage: (agentId: AgentId, text: string) => void
) {
  messages.forEach((msg, i) => {
    setTimeout(() => {
      const agentId = mapRole(msg.role, msg.name);
      addMessage(agentId, msg.text);
    }, i * 700);
  });
}

/** Map backend session status to the local OfficeStage for live progress. */
function statusToStage(status: SessionStatus): OfficeStage {
  switch (status) {
    case "uploaded":
    case "processing":
      return "uploading";
    case "transcribing":
      return "transcribing";
    case "summarizing":
      return "summarizing";
    case "done":
      return "done";
    case "failed":
      return "error";
    default:
      return "summarizing";
  }
}

const STAGE_TICK_LABEL: Partial<Record<OfficeStage, string>> = {
  transcribing: "Ovoz matnga aylantirilmoqda...",
  summarizing: "AI topshiriqlarni aniqlamoqda...",
};

/** Map backend message roles to AgentId values used by Agentogram. */
function mapRole(role: "user" | "kotib" | "xodim", _name: string): AgentId {
  switch (role) {
    case "user":
      return "user";
    case "kotib":
      return "kotib";
    case "xodim":
      // Map employee/member messages to tahlilchi style
      return "tahlilchi";
    default:
      return "yordamchi";
  }
}

export const useOfficeStore = create<OfficeStore>((set, get) => ({
  stage: "idle",
  elapsedSeconds: 0,
  session: null,
  logs: [],
  chatMessages: [],
  typingAgents: [],
  errorMessage: null,
  _recorderRef: null,
  _timerRef: null,

  _playScript: (script: ScriptedMessage[]) => {
    script.forEach((entry) => {
      const delay = entry.delayMs ?? 0;
      const typingDelay = Math.max(0, delay - 600);
      setTimeout(() => {
        set((s) => ({
          typingAgents: Array.from(new Set([...s.typingAgents, entry.agentId])),
        }));
      }, typingDelay);

      setTimeout(() => {
        let replyTarget: ChatMessage | undefined;
        if (entry.replyToHint) {
          const messages = get().chatMessages;
          for (let i = messages.length - 1; i >= 0; i--) {
            if (messages[i].agentId === entry.replyToHint) {
              replyTarget = messages[i];
              break;
            }
          }
        }
        const msg = makeMsg(entry.agentId, entry.text, replyTarget);
        set((s) => ({
          chatMessages: [...s.chatMessages, msg],
          typingAgents: s.typingAgents.filter((a) => a !== entry.agentId),
        }));
      }, delay);
    });
  },

  /** Poll the backend session and reflect its live stage into the store. */
  _pollToDone: async (sessionId: string) => {
    let lastStage: OfficeStage | null = null;

    const final = await pollSession(sessionId, (s) => {
      const stage = statusToStage(s.status);
      // Only push a log line when the stage actually advances (avoids spam)
      if (stage !== lastStage && stage !== "done" && stage !== "error") {
        const label = STAGE_TICK_LABEL[stage];
        set((st) => ({
          stage,
          session: s,
          logs: label ? [...st.logs, makeLog(label, "processing")] : st.logs,
        }));
        if (stage === "transcribing") get()._playScript(onTranscribing());
        if (stage === "summarizing") get()._playScript(onSummarizing());
      } else {
        set({ session: s });
      }
      lastStage = stage;
    });

    if (final.status === "failed") {
      set((s) => ({
        stage: "error",
        session: final,
        errorMessage: final.error_message || "Xatolik yuz berdi",
        // Settle spinners to error so nothing keeps spinning after a failure.
        logs: [
          ...settleLogs(s.logs, "error"),
          makeLog(final.error_message || "Xatolik yuz berdi. Qayta urining.", "error"),
        ],
      }));
      get()._playScript(onError());
      return;
    }

    set((s) => ({
      stage: "done",
      session: final,
      // Settle the in-progress spinners to success — the flow is complete.
      logs: [
        ...settleLogs(s.logs, "success"),
        makeLog(`${final.tasks.length} ta topshiriq muvaffaqiyatli yaratildi!`, "success"),
      ],
    }));
    get()._playScript(onDone(final.tasks.length));

    if (final.messages.length > 0) {
      playSessionMessages(final.messages, (agentId, text) => {
        const msg = makeMsg(agentId, text);
        set((s) => ({ chatMessages: [...s.chatMessages, msg] }));
      });
    }
  },

  sendUserChatMessage: (text: string) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    const userMsg = makeMsg("user", trimmed);
    set((s) => ({ chatMessages: [...s.chatMessages, userMsg] }));
    get()._playScript(onUserMessage(trimmed));
  },

  /** Send a chat message to the real backend and play returned messages into the agentogram. */
  sendChatMessage: async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed) return;

    // Immediately show user message
    const userMsg = makeMsg("user", trimmed);
    set((s) => ({
      chatMessages: [...s.chatMessages, userMsg],
      stage: "uploading",
      logs: [...s.logs, makeLog("Matn tahlilchiga yuborilmoqda...", "processing")],
    }));
    get()._playScript(onUploading());

    try {
      // POST returns immediately; _pollToDone emits the "summarizing" log with
      // real server timing (chat skips transcription — goes straight to AI).
      set({ stage: "summarizing" });

      const created = await createChatSession(trimmed);
      set({ session: created });
      await get()._pollToDone(created.id);
    } catch (err) {
      set((s) => ({
        stage: "error",
        errorMessage: err instanceof Error ? err.message : "Xatolik yuz berdi",
        logs: [...settleLogs(s.logs, "error"), makeLog("Xatolik yuz berdi. Qayta urining.", "error")],
      }));
      get()._playScript(onError());
    }
  },

  startRecording: async () => {
    const recorder = new RecorderService();
    try {
      await recorder.init();
      // Auto-stop at the cap runs the normal stop+submit path, so the audio
      // captured so far is uploaded rather than dropped.
      recorder.start(() => { void get().stopRecording(); });

      const timer = setInterval(() => {
        set((s) => ({ elapsedSeconds: s.elapsedSeconds + 1 }));
      }, 1000);

      set({
        _recorderRef: recorder,
        _timerRef: timer,
        stage: "recording",
        elapsedSeconds: 0,
        logs: [makeLog("Yordamchi ovoz yozishni boshladi", "processing")],
        chatMessages: [],
        typingAgents: [],
        session: null,
        errorMessage: null,
      });
      get()._playScript(onRecordingStart());
    } catch (err) {
      recorder.destroy();
      set({
        stage: "error",
        errorMessage:
          err instanceof Error ? err.message : "Mikrofonga ulanishda xatolik",
        logs: [makeLog("Xatolik yuz berdi. Qayta urining.", "error")],
      });
      get()._playScript(onError());
    }
  },

  stopRecording: async () => {
    const { _recorderRef, _timerRef } = get();

    if (_timerRef) clearInterval(_timerRef);
    set({ _timerRef: null });

    if (!_recorderRef) {
      set({
        stage: "error",
        logs: [...get().logs, makeLog("Xatolik yuz berdi. Qayta urining.", "error")],
      });
      return;
    }

    try {
      const blob = await _recorderRef.stop();
      set({ _recorderRef: null });

      // One real "uploading" log — the POST upload is genuinely happening now.
      // Transcribing / summarizing logs are emitted by _pollToDone with REAL
      // server-reported timing (no fake instant burst, no duplicate lines).
      set((s) => ({
        stage: "uploading",
        logs: [
          ...s.logs,
          makeLog("Ovoz fayli serverga yuborilmoqda...", "processing"),
        ],
      }));
      get()._playScript(onUploading());

      // POST returns immediately (status "transcribing"); poll drives the rest.
      const created = await createAudioSession(blob);
      set({ session: created });
      await get()._pollToDone(created.id);
    } catch (err) {
      set((s) => ({
        stage: "error",
        errorMessage: err instanceof Error ? err.message : "Xatolik yuz berdi",
        logs: [...settleLogs(s.logs, "error"), makeLog("Xatolik yuz berdi. Qayta urining.", "error")],
      }));
      get()._playScript(onError());
    }
  },

  startPdfUpload: async (file: File) => {
    set({
      stage: "uploading",
      elapsedSeconds: 0,
      session: null,
      chatMessages: [],
      typingAgents: [],
      errorMessage: null,
      logs: [makeLog(`PDF fayl yuklanmoqda: ${file.name}`, "processing")],
    });
    get()._playScript(onUploading(file.name));

    try {
      // POST returns immediately; _pollToDone emits transcribing → summarizing
      // → done logs with real server timing (no fake pre-logs / duplicates).
      const created = await createDocumentSession(file);
      set({ session: created });
      await get()._pollToDone(created.id);
    } catch (err) {
      set((s) => ({
        stage: "error",
        errorMessage:
          err instanceof Error ? err.message : "PDF yuklashda xatolik",
        logs: [
          ...settleLogs(s.logs, "error"),
          makeLog("PDF yuklashda xatolik yuz berdi.", "error"),
        ],
      }));
      get()._playScript(onError());
    }
  },

  reset: () => {
    const { _timerRef, _recorderRef } = get();
    if (_timerRef) clearInterval(_timerRef);
    _recorderRef?.destroy();
    set({
      stage: "idle",
      elapsedSeconds: 0,
      session: null,
      logs: [],
      chatMessages: [],
      typingAgents: [],
      errorMessage: null,
      _recorderRef: null,
      _timerRef: null,
    });
  },
}));
