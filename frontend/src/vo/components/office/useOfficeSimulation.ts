"use client";

import { create } from "zustand";

export type WorkflowStage =
  | "idle"
  | "recording"
  | "transcribing"
  | "analyzing"
  | "extracting"
  | "distributing"
  | "complete";

export interface LogEntry {
  id: string;
  time: string;
  stage: WorkflowStage;
  message: string;
  type: "info" | "success" | "processing" | "output";
}

export interface MockTask {
  id: number;
  title: string;
  deputy: string;
  priority: "yuqori" | "o'rta" | "past";
}

export interface MockDoc {
  id: number;
  title: string;
  recipient: string;
}

interface OfficeState {
  stage: WorkflowStage;
  logs: LogEntry[];
  isRunning: boolean;
  results: { tasks: MockTask[]; documents: MockDoc[] };
  startSimulation: () => void;
  resetSimulation: () => void;
}

const MOCK_TASKS: MockTask[] = [
  {
    id: 1,
    title: "Ko'prik ta'mirlash loyihasini ko'rib chiqish",
    deputy: "Aliyev J.",
    priority: "yuqori",
  },
  {
    id: 2,
    title: "Ijtimoiy yordam bo'yicha hisobot tayyorlash",
    deputy: "Karimov B.",
    priority: "o'rta",
  },
  {
    id: 3,
    title: "Maktab qurilishi uchun yer ajratish",
    deputy: "Rahimov S.",
    priority: "yuqori",
  },
];

const MOCK_DOCS: MockDoc[] = [
  {
    id: 1,
    title: "Xat #1 — Ko'prik ta'mirlash",
    recipient: "Aliyev J.",
  },
  {
    id: 2,
    title: "Xat #2 — Ijtimoiy yordam",
    recipient: "Karimov B.",
  },
  {
    id: 3,
    title: "Xat #3 — Maktab qurilishi",
    recipient: "Rahimov S.",
  },
];

function formatTime(): string {
  return new Date().toLocaleTimeString("uz-UZ", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function makeLog(
  stage: WorkflowStage,
  message: string,
  type: LogEntry["type"]
): LogEntry {
  return {
    id: `${Date.now()}-${Math.random()}`,
    time: formatTime(),
    stage,
    message,
    type,
  };
}

const STAGE_LOGS: Record<WorkflowStage, Array<{ message: string; type: LogEntry["type"]; delay: number }>> = {
  idle: [],
  recording: [
    { message: "Ovoz yozish boshlandi", type: "processing", delay: 0 },
    { message: "Kotib mikrofon oldida...", type: "info", delay: 800 },
    { message: "Ovoz signali qayta ishlanmoqda...", type: "processing", delay: 1800 },
  ],
  transcribing: [
    { message: "Kotib yozuvni Teruvchiga olib bormoqda...", type: "info", delay: 0 },
    { message: "Teruvchi transkripsiyani boshlamoqda...", type: "processing", delay: 900 },
    { message: "Matn qayta ishlanmoqda...", type: "processing", delay: 1800 },
  ],
  analyzing: [
    { message: "Transkripsiya Tahlilchiga yuborildi", type: "info", delay: 0 },
    { message: "AI modeli matnni tahlil qilmoqda...", type: "processing", delay: 700 },
    { message: "Topshiriqlar aniqlanmoqda...", type: "processing", delay: 1400 },
  ],
  extracting: [
    { message: "3 ta topshiriq ajratib olindi", type: "success", delay: 0 },
    { message: "O'rinbosarlarga biriktirilmoqda...", type: "processing", delay: 800 },
  ],
  distributing: [
    { message: "Hujjatlar taqsimlash boshlandi", type: "processing", delay: 0 },
    { message: "Aliyev J.ga topshiriq yuborildi", type: "success", delay: 800 },
    { message: "Karimov B.ga topshiriq yuborildi", type: "success", delay: 1600 },
    { message: "Rahimov S.ga topshiriq yuborildi", type: "success", delay: 2400 },
  ],
  complete: [
    { message: "Barcha topshiriqlar muvaffaqiyatli taqsimlandi!", type: "output", delay: 0 },
  ],
};

const STAGE_TIMINGS: Array<{ stage: WorkflowStage; at: number }> = [
  { stage: "recording", at: 0 },
  { stage: "transcribing", at: 3000 },
  { stage: "analyzing", at: 5500 },
  { stage: "extracting", at: 7500 },
  { stage: "distributing", at: 9000 },
  { stage: "complete", at: 12000 },
];

export const useOfficeSimulation = create<OfficeState>((set, get) => ({
  stage: "idle",
  logs: [],
  isRunning: false,
  results: { tasks: [], documents: [] },

  startSimulation: () => {
    if (get().isRunning) return;
    set({ isRunning: true, logs: [], stage: "idle", results: { tasks: [], documents: [] } });

    const timers: ReturnType<typeof setTimeout>[] = [];

    STAGE_TIMINGS.forEach(({ stage, at }) => {
      const t = setTimeout(() => {
        set({ stage });

        const stageLogs = STAGE_LOGS[stage];
        stageLogs.forEach(({ message, type, delay }) => {
          const lt = setTimeout(() => {
            set((s) => ({
              logs: [...s.logs, makeLog(stage, message, type)],
            }));
          }, delay);
          timers.push(lt);
        });

        if (stage === "complete") {
          setTimeout(() => {
            set({
              isRunning: false,
              results: { tasks: MOCK_TASKS, documents: MOCK_DOCS },
            });
          }, 500);
        }
      }, at);
      timers.push(t);
    });
  },

  resetSimulation: () => {
    set({
      stage: "idle",
      logs: [],
      isRunning: false,
      results: { tasks: [], documents: [] },
    });
  },
}));
