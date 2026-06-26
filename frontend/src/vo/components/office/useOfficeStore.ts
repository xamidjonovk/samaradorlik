"use client";
import { create } from "zustand";
import { RecorderService } from "@vo/lib/recorder";
import {
  createAudioSession,
  createDocumentSession,
  createChatSession,
} from "@vo/lib/api";
import type { Session } from "@vo/lib/types";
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
      set((s) => ({
        stage: "summarizing",
        logs: [...s.logs, makeLog("AI topshiriqlarni aniqlamoqda...", "processing")],
      }));
      get()._playScript(onSummarizing());

      const session = await createChatSession(trimmed);

      set((s) => ({
        stage: "done",
        session,
        logs: [
          ...s.logs,
          makeLog(
            `${session.tasks.length} ta topshiriq yaratildi!`,
            "success"
          ),
        ],
      }));
      get()._playScript(onDone(session.tasks.length));

      // Stagger real backend messages
      if (session.messages.length > 0) {
        playSessionMessages(session.messages, (agentId, text) => {
          const msg = makeMsg(agentId, text);
          set((s) => ({ chatMessages: [...s.chatMessages, msg] }));
        });
      }
    } catch (err) {
      set((s) => ({
        stage: "error",
        errorMessage: err instanceof Error ? err.message : "Xatolik yuz berdi",
        logs: [...s.logs, makeLog("Xatolik yuz berdi. Qayta urining.", "error")],
      }));
      get()._playScript(onError());
    }
  },

  startRecording: async () => {
    const recorder = new RecorderService();
    try {
      await recorder.init();
      recorder.start();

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

      set((s) => ({
        stage: "uploading",
        logs: [
          ...s.logs,
          makeLog("Ovoz fayli serverga yuborilmoqda...", "processing"),
        ],
      }));
      get()._playScript(onUploading());

      set((s) => ({
        stage: "transcribing",
        logs: [...s.logs, makeLog("Ovoz tahlil qilinmoqda...", "processing")],
      }));
      get()._playScript(onTranscribing());

      set((s) => ({
        stage: "summarizing",
        logs: [
          ...s.logs,
          makeLog("AI tahlilchi topshiriqlarni aniqlamoqda...", "processing"),
        ],
      }));
      get()._playScript(onSummarizing());

      const session = await createAudioSession(blob);

      set((s) => ({
        stage: "done",
        session,
        logs: [
          ...s.logs,
          makeLog(
            `${session.tasks.length} ta topshiriq muvaffaqiyatli yaratildi!`,
            "success"
          ),
        ],
      }));
      get()._playScript(onDone(session.tasks.length));

      if (session.messages.length > 0) {
        playSessionMessages(session.messages, (agentId, text) => {
          const msg = makeMsg(agentId, text);
          set((s) => ({ chatMessages: [...s.chatMessages, msg] }));
        });
      }
    } catch (err) {
      set((s) => ({
        stage: "error",
        errorMessage: err instanceof Error ? err.message : "Xatolik yuz berdi",
        logs: [...s.logs, makeLog("Xatolik yuz berdi. Qayta urining.", "error")],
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
      set((s) => ({
        stage: "transcribing",
        logs: [...s.logs, makeLog("Hujjat matni o'qilmoqda...", "processing")],
      }));
      get()._playScript(onTranscribing());

      set((s) => ({
        stage: "summarizing",
        logs: [
          ...s.logs,
          makeLog("AI tahlilchi topshiriqlarni aniqlamoqda...", "processing"),
        ],
      }));
      get()._playScript(onSummarizing());

      const session = await createDocumentSession(file);

      set((s) => ({
        stage: "done",
        session,
        logs: [
          ...s.logs,
          makeLog(
            `${session.tasks.length} ta topshiriq muvaffaqiyatli yaratildi!`,
            "success"
          ),
        ],
      }));
      get()._playScript(onDone(session.tasks.length));

      if (session.messages.length > 0) {
        playSessionMessages(session.messages, (agentId, text) => {
          const msg = makeMsg(agentId, text);
          set((s) => ({ chatMessages: [...s.chatMessages, msg] }));
        });
      }
    } catch (err) {
      set((s) => ({
        stage: "error",
        errorMessage:
          err instanceof Error ? err.message : "PDF yuklashda xatolik",
        logs: [
          ...s.logs,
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
