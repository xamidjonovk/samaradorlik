"use client";

import { useEffect, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import {
  CheckCircle2,
  Loader2,
  Info,
  FileText,
  AlertCircle,
  Sparkles,
} from "lucide-react";
import type { LogEntry, OfficeStage } from "./useOfficeStore";
import type { Session } from "@vo/lib/types";

// ─── Types ────────────────────────────────────────────────────────────────────

interface ActivityLogProps {
  logs: LogEntry[];
  /** The live/completed backend session (named `recording` for legacy call sites). */
  recording: Session | null;
  stage: OfficeStage;
}

// ─── Config ───────────────────────────────────────────────────────────────────

const TYPE_CONFIG = {
  info: {
    icon: Info,
    textColor: "text-slate-700",
    borderColor: "border-slate-300",
    bgColor: "bg-slate-50",
    iconColor: "text-slate-500",
    spin: false,
  },
  processing: {
    icon: Loader2,
    textColor: "text-blue-700",
    borderColor: "border-blue-400",
    bgColor: "bg-blue-50",
    iconColor: "text-blue-600",
    spin: true,
  },
  success: {
    icon: CheckCircle2,
    textColor: "text-emerald-700",
    borderColor: "border-emerald-400",
    bgColor: "bg-emerald-50",
    iconColor: "text-emerald-600",
    spin: false,
  },
  error: {
    icon: AlertCircle,
    textColor: "text-red-700",
    borderColor: "border-red-400",
    bgColor: "bg-red-50",
    iconColor: "text-red-600",
    spin: false,
  },
  output: {
    icon: Sparkles,
    textColor: "text-amber-700",
    borderColor: "border-amber-400",
    bgColor: "bg-amber-50",
    iconColor: "text-amber-600",
    spin: false,
  },
} as const;

const PRIORITY_STYLES: Record<string, string> = {
  yuqori: "bg-red-100 text-red-700 border border-red-300",
  "o'rta": "bg-amber-100 text-amber-700 border border-amber-300",
  past: "bg-emerald-100 text-emerald-700 border border-emerald-300",
};

// ─── Log item ─────────────────────────────────────────────────────────────────

function LogItem({ entry }: { entry: LogEntry }) {
  const config = TYPE_CONFIG[entry.type];
  const Icon = config.icon;

  return (
    <motion.div
      initial={{ opacity: 0, x: 24 }}
      animate={{ opacity: 1, x: 0 }}
      exit={{ opacity: 0, x: -10 }}
      transition={{ duration: 0.3, ease: "easeOut" }}
      className={`flex items-start gap-2.5 px-3 py-2.5 border-l-2 rounded-r-lg ${config.textColor} ${config.borderColor} ${config.bgColor}`}
    >
      <Icon
        className={`w-3.5 h-3.5 mt-0.5 shrink-0 ${config.iconColor} ${config.spin ? "animate-spin" : ""}`}
      />
      <div className="flex-1 min-w-0">
        <p className="text-xs leading-relaxed break-words">{entry.message}</p>
      </div>
      <span className="text-[10px] text-slate-400 font-mono shrink-0 mt-0.5 tabular-nums">
        {entry.time}
      </span>
    </motion.div>
  );
}

// ─── ActivityLog ──────────────────────────────────────────────────────────────

export function ActivityLog({ logs, recording, stage }: ActivityLogProps) {
  const logsEndRef = useRef<HTMLDivElement>(null);
  const [summaryOpen, setSummaryOpen] = useState(false);
  const isDone = stage === "done" && recording !== null;

  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [logs]);

  return (
    <div className="flex flex-col h-full bg-white">
      {/* Header */}
      <div className="px-4 py-3.5 border-b border-slate-200 shrink-0 bg-gradient-to-b from-slate-50 to-white">
        <div className="flex items-center gap-2.5">
          <motion.div
            className={`w-2.5 h-2.5 rounded-full ring-4 transition-colors ${
              stage === "idle"
                ? "bg-slate-300 ring-slate-200/60"
                : stage === "done"
                ? "bg-emerald-500 ring-emerald-100"
                : stage === "error"
                ? "bg-red-500 ring-red-100"
                : "bg-blue-500 ring-blue-100"
            }`}
            animate={
              stage !== "idle" && stage !== "done" && stage !== "error"
                ? { opacity: [1, 0.45, 1] }
                : {}
            }
            transition={{ duration: 1, repeat: Infinity }}
          />
          <h2 className="text-sm font-bold text-slate-900 tracking-tight">Faoliyat Jurnali</h2>
        </div>
        <p className="text-[11px] text-slate-500 mt-1 ml-5 font-medium">
          {stage === "idle"
            ? "Kutilmoqda..."
            : stage === "done"
            ? `${logs.length} ta hodisa qayd etildi`
            : stage === "error"
            ? "Xatolik yuz berdi"
            : "Jarayon davom etmoqda..."}
        </p>
      </div>

      {/* Log entries */}
      <div className="flex-1 overflow-y-auto px-3 py-3 space-y-2 min-h-0 bg-slate-50/40">
        {logs.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full gap-3 text-slate-300">
            <div className="w-14 h-14 rounded-full bg-slate-100 flex items-center justify-center">
              <AlertCircle className="w-7 h-7 text-slate-400" />
            </div>
            <p className="text-xs text-center text-slate-500 font-medium leading-relaxed">
              Ovoz yozishni boshlash uchun
              <br />
              mikrofon tugmasini bosing
            </p>
          </div>
        )}

        <AnimatePresence initial={false}>
          {logs.map((entry) => (
            <LogItem key={entry.id} entry={entry} />
          ))}
        </AnimatePresence>

        <div ref={logsEndRef} />
      </div>

      {/* Results panel — only when done */}
      <AnimatePresence>
        {isDone && recording && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.4, ease: "easeOut" }}
            className="border-t border-emerald-200 bg-gradient-to-b from-emerald-50 to-white shrink-0 overflow-hidden"
          >
            <div className="px-3 py-3.5 space-y-3 max-h-80 overflow-y-auto">
              {/* Divider */}
              <div className="flex items-center gap-2">
                <div className="flex-1 h-px bg-emerald-200" />
                <span className="text-[10px] text-emerald-700 font-bold tracking-widest uppercase">
                  Natijalar
                </span>
                <div className="flex-1 h-px bg-emerald-200" />
              </div>

              {/* Summary — click to view full */}
              {recording.summary && (
                <button
                  type="button"
                  onClick={() => setSummaryOpen(true)}
                  className="w-full text-left p-3 rounded-xl bg-white border border-slate-200 hover:border-blue-400 hover:shadow-md transition-all group cursor-pointer"
                  aria-label="To'liq xulosani ochish"
                >
                  <div className="flex items-center justify-between mb-1.5">
                    <p className="text-[10px] text-slate-500 uppercase tracking-wider font-bold">
                      Xulosa
                    </p>
                    <span className="text-[10px] text-blue-600 group-hover:text-blue-700 font-bold inline-flex items-center gap-0.5">
                      To'liq ko'rish →
                    </span>
                  </div>
                  <p className="text-xs text-slate-700 leading-relaxed line-clamp-4">
                    {recording.summary}
                  </p>
                </button>
              )}

              {/* Tasks */}
              {recording.tasks.length > 0 && (
                <div className="space-y-2">
                  <p className="text-[10px] text-slate-500 uppercase tracking-wider font-bold">
                    Topshiriqlar ({recording.tasks.length})
                  </p>
                  {recording.tasks.map((task, i) => (
                    <motion.div
                      key={task.id}
                      initial={{ opacity: 0, y: 6 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: i * 0.08 }}
                      className="p-3 rounded-xl bg-white border border-slate-200 hover:border-slate-300 hover:shadow-sm transition-all"
                    >
                      <div className="flex items-start gap-2 mb-2">
                        <FileText className="w-3.5 h-3.5 text-blue-600 shrink-0 mt-0.5" />
                        <p className="text-xs text-slate-800 leading-relaxed font-medium">{task.title}</p>
                      </div>
                      <div className="flex items-center justify-between pl-5">
                        <span className="text-[10px] text-slate-500 font-medium">{task.assignee_name ?? "—"}</span>
                        <span
                          className={`text-[9px] px-1.5 py-0.5 rounded font-semibold uppercase tracking-wide ${
                            PRIORITY_STYLES[task.priority] ?? ""
                          }`}
                        >
                          {task.priority}
                        </span>
                      </div>
                    </motion.div>
                  ))}
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Full summary modal */}
      <AnimatePresence>
        {summaryOpen && recording?.summary && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-900/40 backdrop-blur-sm p-4"
            onClick={() => setSummaryOpen(false)}
            role="dialog"
            aria-modal="true"
            aria-label="To'liq xulosa"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.94, y: 12 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: 6 }}
              transition={{ duration: 0.25, ease: "easeOut" }}
              onClick={(e: React.MouseEvent) => e.stopPropagation()}
              className="relative w-full max-w-2xl max-h-[80vh] overflow-hidden rounded-2xl bg-white border border-slate-200 shadow-2xl flex flex-col"
            >
              {/* Header */}
              <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200 bg-gradient-to-r from-blue-50 to-white">
                <div className="flex items-center gap-2.5">
                  <div className="w-8 h-8 rounded-lg bg-blue-100 flex items-center justify-center">
                    <Sparkles className="w-4 h-4 text-blue-600" />
                  </div>
                  <h3 className="text-base font-bold text-slate-900 tracking-tight">
                    To'liq xulosa
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => setSummaryOpen(false)}
                  className="w-9 h-9 flex items-center justify-center rounded-lg text-slate-400 hover:text-slate-900 hover:bg-slate-100 transition-colors"
                  aria-label="Yopish"
                >
                  ✕
                </button>
              </div>

              {/* Body */}
              <div className="flex-1 overflow-y-auto px-5 py-5">
                <p className="text-sm text-slate-700 leading-relaxed whitespace-pre-wrap">
                  {recording.summary}
                </p>
              </div>

              {/* Footer */}
              <div className="px-5 py-3 border-t border-slate-200 bg-slate-50 flex justify-end">
                <button
                  type="button"
                  onClick={() => setSummaryOpen(false)}
                  className="px-4 py-2 rounded-lg text-xs font-bold text-white bg-blue-600 hover:bg-blue-700 transition-colors"
                >
                  Yopish
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
