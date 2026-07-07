"use client";

import { useEffect, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { RotateCcw, CheckCircle2, ListTodo, Activity, MessagesSquare } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { ActivityLog } from "./ActivityLog";
import { Agentogram } from "./Agentogram";

// Three.js/WebGL must never run on the server — load it client-only
const OfficeCanvas = dynamic(
  () => import("./OfficeCanvas3D").then((m) => ({ default: m.OfficeCanvas })),
  {
    ssr: false,
    loading: () => (
      <div className="w-full h-full flex items-center justify-center bg-[#060A12]">
        <div className="flex flex-col items-center gap-3 text-white/30">
          <div className="w-8 h-8 border-2 border-white/20 border-t-sky-500 rounded-full animate-spin" />
          <span className="text-xs">Virtual ofis yuklanmoqda...</span>
        </div>
      </div>
    ),
  }
);
import { useOfficeStore } from "./useOfficeStore";
import type { Deputy } from "@vo/lib/types";
import type { Member } from "@vo/lib/types";
import { getOffice } from "@vo/lib/api";

/** Humanize the system role enum for the desk label. */
function humanizeRole(role: string): string {
  switch (role) {
    case "rahbar": return "Rahbar";
    case "bolim_boshlighi": return "Bo'lim boshlig'i";
    case "xodim": return "Xodim";
    case "reviewer": return "Nazoratchi";
    case "kuzatuvchi": return "Kuzatuvchi";
    case "super_admin": return "Administrator";
    default: return role;
  }
}

/** Convert a backend Member to the legacy Deputy shape that OfficeCanvas expects.
 * Keeps the real member UUID as id (so task delivery animation + keys are correct)
 * and uses the member's department (or humanized role) as the desk label. */
function memberToDeputy(m: Member): Deputy {
  return {
    id: m.id, // real member uuid — must be stable & unique per member
    full_name: m.full_name,
    position: m.department_name || humanizeRole(m.role),
    responsibility_areas: m.department_name ? [m.department_name] : [],
    phone: null,
    email: null,
    is_governor: m.level === 0,
  };
}

const STAGE_LABELS: Record<string, string> = {
  idle:         "Tayyor",
  recording:    "Yozilmoqda",
  uploading:    "Yuborilmoqda",
  transcribing: "Transkripsiya",
  summarizing:  "Tahlil",
  done:         "Yakunlandi",
  error:        "Xatolik",
};

const STAGE_ORDER = ["idle", "recording", "uploading", "transcribing", "summarizing", "done"];
const STEPS = [
  { key: "recording",    label: "Ovoz" },
  { key: "uploading",    label: "Yuklash" },
  { key: "transcribing", label: "Transkripsiya" },
  { key: "summarizing",  label: "Tahlil" },
  { key: "done",         label: "Tayyor" },
] as const;

function formatTime(secs: number) {
  const m = Math.floor(secs / 60).toString().padStart(2, "0");
  const s = (secs % 60).toString().padStart(2, "0");
  return `${m}:${s}`;
}

export function OfficePage() {
  const {
    stage,
    elapsedSeconds,
    session,
    logs,
    startRecording,
    stopRecording,
    startPdfUpload,
    reset,
  } = useOfficeStore();

  const [deputies, setDeputies] = useState<Deputy[]>([]);
  const [sidebarTab, setSidebarTab] = useState<"activity" | "agentogram">("activity");

  useEffect(() => {
    getOffice()
      .then((office) => {
        // Filter out the top-level owner (governor-equivalent) — they sit in their own room.
        const members = office.members.filter((m) => m.level > 0);
        setDeputies(members.map(memberToDeputy));
      })
      .catch(() => {});
  }, []);

  // Build a legacy Recording-like object from Session for ActivityLog (which still types it as Recording)
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const recordingCompat = session ? (session as any) : null;

  const isIdle      = stage === "idle";
  const isDone      = stage === "done";
  const isRecording = stage === "recording";
  const isError     = stage === "error";
  const showReset   = !isIdle;

  const handlePdfUpload = async (file: File) => {
    try {
      await startPdfUpload(file);
    } catch (err) {
      console.error("PDF upload failed:", err);
    }
  };

  const currentIdx = STAGE_ORDER.indexOf(stage);

  return (
    <div className="flex h-full min-h-0 bg-slate-50 overflow-hidden">

      {/* ── Left: Canvas fills everything ── */}
      <div className="flex-1 flex flex-col min-w-0">

        {/* ── Top bar (clean white, daytime) ── */}
        <div className="flex items-center gap-3 px-5 py-2.5 border-b border-slate-200 shrink-0 bg-white shadow-[0_1px_3px_rgba(15,23,42,0.04)]">

          {/* Topshiriqlar — link to tasks page */}
          <Link
            href="/tasks"
            className="shrink-0 flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[11px] font-bold text-blue-700 bg-blue-50 border border-blue-200 hover:bg-blue-100 hover:border-blue-300 transition-all"
          >
            <ListTodo className="w-3.5 h-3.5" />
            Topshiriqlar
          </Link>

          {/* Step pipeline */}
          <div className="flex-1 flex items-center gap-1 overflow-x-auto px-2">
            {STEPS.map((step, i) => {
              const stepIdx = STAGE_ORDER.indexOf(step.key);
              // When the whole flow is done, every step (incl. the final "Tayyor")
              // is complete — otherwise the last step would stick as "current" blue.
              const isPast    = isDone || currentIdx > stepIdx;
              const isCurrent = !isDone && stage === step.key;
              return (
                <div key={step.key} className="flex items-center gap-1 shrink-0">
                  <div className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10.5px] font-bold transition-all duration-300 ${
                    isCurrent
                      ? "bg-blue-100 text-blue-700 ring-2 ring-blue-300"
                      : isPast
                      ? "bg-emerald-100 text-emerald-700"
                      : "bg-slate-100 text-slate-400"
                  }`}>
                    {isPast && <CheckCircle2 className="w-3 h-3 shrink-0" />}
                    {step.label}
                  </div>
                  {i < STEPS.length - 1 && (
                    <div className={`w-3 h-0.5 rounded transition-colors ${isPast ? "bg-emerald-400" : "bg-slate-200"}`} />
                  )}
                </div>
              );
            })}
          </div>

          {/* Right badges */}
          <div className="flex items-center gap-2 shrink-0">
            {/* REC badge */}
            <AnimatePresence>
              {isRecording && (
                <motion.div
                  initial={{ opacity: 0, scale: 0.85 }}
                  animate={{ opacity: 1, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.85 }}
                  className="flex items-center gap-1.5 px-3 py-1 rounded-full bg-red-50 border border-red-200 shadow-sm"
                >
                  <motion.div
                    className="w-1.5 h-1.5 rounded-full bg-red-600"
                    animate={{ opacity: [1, 0.3, 1] }}
                    transition={{ duration: 0.8, repeat: Infinity }}
                  />
                  <span className="text-[10px] font-bold text-red-700 tracking-widest">REC</span>
                  <span className="text-[10px] font-mono text-red-700 tabular-nums font-semibold">
                    {formatTime(elapsedSeconds)}
                  </span>
                </motion.div>
              )}
            </AnimatePresence>

            {/* Stage badge */}
            {!isIdle && !isRecording && (
              <div className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[10.5px] font-bold border ${
                isDone  ? "bg-emerald-50 text-emerald-700 border-emerald-300"
                : isError ? "bg-red-50 text-red-700 border-red-300"
                : "bg-blue-50 text-blue-700 border-blue-300"
              }`}>
                {isDone ? <CheckCircle2 className="w-3.5 h-3.5" />
                  : !isError ? (
                    <motion.div className="w-1.5 h-1.5 rounded-full bg-blue-600"
                      animate={{ opacity: [1, 0.3, 1] }}
                      transition={{ duration: 1, repeat: Infinity }}
                    />
                  ) : null}
                {STAGE_LABELS[stage]}
              </div>
            )}

            {/* Reset */}
            {showReset && (
              <motion.button
                whileHover={{ scale: 1.05 }} whileTap={{ scale: 0.95 }}
                onClick={reset}
                className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[10.5px] font-semibold text-slate-600 hover:text-slate-900 bg-slate-100 hover:bg-slate-200 transition-all"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Qayta
              </motion.button>
            )}
          </div>
        </div>


        {/* ── Canvas: takes all remaining vertical space ── */}
        <div className="flex-1 min-h-0 overflow-hidden">
          <OfficeCanvas
            stage={stage}
            elapsedSeconds={elapsedSeconds}
            deputies={deputies}
            recording={recordingCompat}
            onStart={startRecording}
            onStop={stopRecording}
            onReset={reset}
            onPdfUpload={handlePdfUpload}
          />
        </div>
      </div>

      {/* ── Right: Tabbed sidebar (Faoliyatlar / Agentogram) ── */}
      <div className="w-80 border-l border-slate-200 flex flex-col bg-white shrink-0 shadow-[-2px_0_8px_rgba(15,23,42,0.04)]">
        {/* Tab switcher */}
        <div
          className="grid grid-cols-2 border-b border-slate-200 bg-slate-50 shrink-0"
          role="tablist"
          aria-label="Yon panel bo'limlari"
        >
          <button
            type="button"
            role="tab"
            aria-selected={sidebarTab === "activity"}
            onClick={() => setSidebarTab("activity")}
            className={`relative flex items-center justify-center gap-1.5 py-2.5 text-[12px] font-bold transition-colors
              ${sidebarTab === "activity"
                ? "text-blue-700 bg-white"
                : "text-slate-500 hover:text-slate-800 hover:bg-white/60"}`}
          >
            <Activity className="w-3.5 h-3.5" />
            Faoliyatlar
            {sidebarTab === "activity" && (
              <motion.span
                layoutId="sidebar-tab-underline"
                className="absolute bottom-0 left-3 right-3 h-0.5 bg-blue-600 rounded-t-full"
              />
            )}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={sidebarTab === "agentogram"}
            onClick={() => setSidebarTab("agentogram")}
            className={`relative flex items-center justify-center gap-1.5 py-2.5 text-[12px] font-bold transition-colors
              ${sidebarTab === "agentogram"
                ? "text-blue-700 bg-white"
                : "text-slate-500 hover:text-slate-800 hover:bg-white/60"}`}
          >
            <MessagesSquare className="w-3.5 h-3.5" />
            Agentogram
            {sidebarTab === "agentogram" && (
              <motion.span
                layoutId="sidebar-tab-underline"
                className="absolute bottom-0 left-3 right-3 h-0.5 bg-blue-600 rounded-t-full"
              />
            )}
          </button>
        </div>

        {/* Tab content — keep both mounted (display:hidden when inactive) so chat state survives switching */}
        <div className="flex-1 min-h-0 relative">
          <div
            className={`absolute inset-0 ${sidebarTab === "activity" ? "block" : "hidden"}`}
            role="tabpanel"
          >
            <ActivityLog logs={logs} recording={session} stage={stage} />
          </div>
          <div
            className={`absolute inset-0 ${sidebarTab === "agentogram" ? "block" : "hidden"}`}
            role="tabpanel"
          >
            <Agentogram />
          </div>
        </div>
      </div>
    </div>
  );
}
