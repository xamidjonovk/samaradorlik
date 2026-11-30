/**
 * Agent metadata and stage-driven message scripts for the Agentogram chat.
 * Keep this file pure — no React, no Zustand — so it stays trivially testable.
 */

export type AgentId = "user" | "yordamchi" | "kotib" | "tahlilchi" | "devon" | "system";

export interface AgentMeta {
  id: AgentId;
  name: string;
  /** Role description shown in the group info */
  role: string;
  /** Tailwind color family used for bubble + avatar (one of the design palette) */
  accent: "blue" | "indigo" | "violet" | "teal" | "slate" | "amber";
  /** 2-letter initials used in the circular avatar */
  initials: string;
}

export const AGENTS: Record<AgentId, AgentMeta> = {
  user: {
    id: "user",
    name: "Siz",
    role: "Foydalanuvchi",
    accent: "slate",
    initials: "SZ",
  },
  yordamchi: {
    id: "yordamchi",
    name: "Yordamchi",
    role: "Ovoz yozuvchi yordamchi",
    accent: "blue",
    initials: "YO",
  },
  kotib: {
    id: "kotib",
    name: "Kotib",
    role: "Matnga aylantiruvchi kotib",
    accent: "indigo",
    initials: "KT",
  },
  tahlilchi: {
    id: "tahlilchi",
    name: "Tahlilchi",
    role: "AI tahlilchi",
    accent: "violet",
    initials: "TH",
  },
  devon: {
    id: "devon",
    name: "Devonxona",
    role: "Devonxona xodimi",
    accent: "teal",
    initials: "DV",
  },
  system: {
    id: "system",
    name: "Tizim",
    role: "Tizim xabari",
    accent: "amber",
    initials: "·",
  },
};

/** Color tokens per accent — used by both bubble and avatar. */
export const ACCENT_COLORS = {
  blue:   { bg: "bg-blue-600",    bubble: "bg-blue-50  text-blue-900  border-blue-200",   name: "text-blue-700" },
  indigo: { bg: "bg-indigo-600",  bubble: "bg-indigo-50 text-indigo-900 border-indigo-200", name: "text-indigo-700" },
  violet: { bg: "bg-violet-600",  bubble: "bg-violet-50 text-violet-900 border-violet-200", name: "text-violet-700" },
  teal:   { bg: "bg-teal-600",    bubble: "bg-teal-50  text-teal-900  border-teal-200",   name: "text-teal-700" },
  slate:  { bg: "bg-slate-700",   bubble: "bg-blue-600 text-white      border-blue-700",   name: "text-slate-700" },
  amber:  { bg: "bg-amber-500",   bubble: "bg-amber-50  text-amber-900 border-amber-200",  name: "text-amber-700" },
} as const;

// ─── Pipeline → message scripts ──────────────────────────────────────────────

export interface ScriptedMessage {
  agentId: AgentId;
  text: string;
  /** Optional id of a previous message this is replying to (resolved at runtime) */
  replyToHint?: AgentId;
  /** Delay before posting, milliseconds — staggers the dialogue */
  delayMs?: number;
}

const pick = <T,>(arr: T[]): T => arr[Math.floor(Math.random() * arr.length)];

/** Messages triggered when audio recording starts */
export function onRecordingStart(): ScriptedMessage[] {
  return [
    {
      agentId: "yordamchi",
      text: pick([
        "Salom! Mikrofonni yoqdim, sizni tinglayapman 🎙️",
        "Tayyorman. Tushiringizni so'zlang, men yozib olaman.",
        "Ovoz yozish boshlandi. Erkin so'zlashing — tushunaman.",
      ]),
      delayMs: 300,
    },
  ];
}

/** Messages when recording is stopped and uploading begins */
export function onUploading(filename?: string): ScriptedMessage[] {
  const isPdf = !!filename;
  return [
    {
      agentId: "yordamchi",
      text: isPdf
        ? `📎 Hujjat qabul qilindi: ${filename}. Kotibga uzatdim.`
        : pick([
            "Ovoz yozuvi tugadi. Faylni serverga yubordim.",
            "Yozuv yakunlandi. Endi kotibga uzatyapman.",
          ]),
      delayMs: 200,
    },
    {
      agentId: "kotib",
      text: pick([
        "Faylni oldim. Matnga aylantirishni boshlayman.",
        "Qabul qildim. Hozir transkripsiya qilaman.",
      ]),
      replyToHint: "yordamchi",
      delayMs: 1400,
    },
  ];
}

/** Messages during transcription phase */
export function onTranscribing(): ScriptedMessage[] {
  return [
    {
      agentId: "kotib",
      text: pick([
        "Matnga aylantiraman... bir necha soniya kuting.",
        "Ovozni tahlil qilyapman, og'zaki so'zlarni yozib chiqaman.",
      ]),
      delayMs: 200,
    },
  ];
}

/** Messages when summarization starts */
export function onSummarizing(): ScriptedMessage[] {
  return [
    {
      agentId: "kotib",
      text: pick([
        "Matn tayyor ✅. @Tahlilchi senga uzatdim.",
        "Transkripsiya yakunlandi. Tahlilchiga yo'naltirdim.",
      ]),
      delayMs: 200,
    },
    {
      agentId: "tahlilchi",
      text: pick([
        "Qabul qildim. Topshiriqlarni aniqlab, kerakli rahbarlarga taqsimlayman.",
        "Matnni o'qidim. Endi muhim topshiriqlarni ajratib, masʼullarni belgilayman.",
      ]),
      replyToHint: "kotib",
      delayMs: 1600,
    },
  ];
}

/** Messages when processing completes successfully */
export function onDone(taskCount: number): ScriptedMessage[] {
  return [
    {
      agentId: "tahlilchi",
      text: `Tahlil yakunlandi. ${taskCount} ta topshiriq aniqlandi.\nHar biri tegishli rahbariyat aʼzosiga taqsimlandi.`,
      delayMs: 200,
    },
    {
      agentId: "devon",
      text: pick([
        "Rahmat. Hujjatlarni tayyorlab, rahbarlarning xonalariga tarqataman 📂",
        "Qabul qildim. Har bir topshiriqni rasmiy xat shaklida ishlab chiqaman.",
      ]),
      replyToHint: "tahlilchi",
      delayMs: 1400,
    },
    {
      agentId: "devon",
      text: "Tarqatish yakunlandi ✓",
      delayMs: 3200,
    },
  ];
}

/** Messages on error */
export function onError(): ScriptedMessage[] {
  return [
    {
      agentId: "system",
      text: "⚠️ Jarayonda xatolik yuz berdi. Iltimos, qaytadan urinib ko'ring.",
      delayMs: 100,
    },
  ];
}

/** Canned reply when user sends a free-form message */
export function onUserMessage(text: string): ScriptedMessage[] {
  const trimmed = text.trim().toLowerCase();
  const isGreeting = /^(salom|assalom|hi|hello|hey)/.test(trimmed);

  if (isGreeting) {
    return [
      {
        agentId: "yordamchi",
        text: pick([
          "Salom! Buyurug'ingizni tinglayman 🙂",
          "Assalomu alaykum. Sizga qanday yordam bera olaman?",
        ]),
        delayMs: 700,
      },
    ];
  }

  // Treat as a task request — Yordamchi acknowledges, Tahlilchi prepares,
  // backend can later be wired to actually execute via /recordings/text.
  return [
    {
      agentId: "yordamchi",
      text: pick([
        "Yozma topshiriqni qabul qildim. Hozir tahlilchiga yo'naltiraman.",
        "Tushundim. Tahlilga uzatdim, javobni tayyorlaymiz.",
      ]),
      delayMs: 800,
    },
    {
      agentId: "tahlilchi",
      text: pick([
        "So'rovni o'qidim. Topshiriqlarni aniqlab, masʼullarga taqsimlayman...",
        "Matn qabul qilindi. Tegishli rahbarlarni belgilayman.",
      ]),
      replyToHint: "yordamchi",
      delayMs: 2200,
    },
  ];
}
