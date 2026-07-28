"use client";

/**
 * VirtualOfficeClient — entry component for both virtual-office routes.
 *
 * view="office"   → live 3D office experience with voice / chat / PDF input
 * view="history"  → session history list + read-only session detail
 *
 * Gated by the "virtual_office:view" permission.
 */

import dynamic from "next/dynamic";
import { useEffect, useState, useCallback } from "react";
import { useHasPermission } from "@/hooks/use-permissions";
import { listSessions, getSession, getDepartment } from "@vo/lib/api";
import type {
  SessionListItem,
  Session,
  DeptStructure,
  Member,
} from "@vo/lib/types";
import { formatDate } from "@vo/lib/format";

// ─── Lazy-load the heavy 3D office (SSR must be off for Three.js) ─────────────

const OfficePage = dynamic(
  () =>
    import("@vo/components/office/OfficePage").then((m) => ({
      default: m.OfficePage,
    })),
  {
    ssr: false,
    loading: () => (
      <div className="flex items-center justify-center h-[60vh] text-slate-400 text-sm">
        Virtual ofis yuklanmoqda...
      </div>
    ),
  }
);

// ─── Types ────────────────────────────────────────────────────────────────────

interface VirtualOfficeClientProps {
  view: "office" | "history";
}

// ─── Permission gate ──────────────────────────────────────────────────────────

function AccessDenied() {
  return (
    <div className="flex items-center justify-center min-h-[40vh]">
      <div className="text-center space-y-2">
        <p className="text-lg font-semibold text-slate-800">Ruxsat yo'q</p>
        <p className="text-sm text-slate-500">
          Virtual ofisga kirish huquqingiz yo'q.
        </p>
      </div>
    </div>
  );
}

// ─── History view ─────────────────────────────────────────────────────────────

const SOURCE_LABELS: Record<string, string> = {
  audio:    "Ovoz",
  chat:     "Chat",
  document: "Hujjat",
};

const STATUS_STYLES: Record<string, string> = {
  done:       "bg-emerald-100 text-emerald-700",
  processing: "bg-blue-100 text-blue-700",
  failed:     "bg-red-100 text-red-700",
};

const STATUS_LABELS: Record<string, string> = {
  done:       "Yakunlandi",
  processing: "Bajarilmoqda",
  failed:     "Xatolik",
};

const PRIORITY_STYLES: Record<string, string> = {
  high:   "bg-red-100 text-red-700",
  medium: "bg-amber-100 text-amber-700",
  low:    "bg-emerald-100 text-emerald-700",
};

const PRIORITY_LABELS: Record<string, string> = {
  high:   "Yuqori",
  medium: "O'rta",
  low:    "Past",
};

function SessionDetail({
  session,
  onClose,
}: {
  session: Session;
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4">
      <div className="w-full max-w-2xl max-h-[85vh] overflow-hidden rounded-2xl bg-white shadow-2xl flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 bg-slate-50 shrink-0">
          <div>
            <p className="text-xs text-slate-500 font-medium uppercase tracking-wider">
              {SOURCE_LABELS[session.source_type] ?? session.source_type} &middot;{" "}
              {formatDate(session.created_at)}
            </p>
            <h2 className="text-base font-bold text-slate-900 mt-0.5">
              Seans tafsilotlari
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Yopish"
            className="w-9 h-9 flex items-center justify-center rounded-lg text-slate-400 hover:text-slate-900 hover:bg-slate-100 transition-colors"
          >
            ✕
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5">
          {/* Summary */}
          {session.summary && (
            <div className="p-4 rounded-xl bg-blue-50 border border-blue-100">
              <p className="text-xs text-blue-600 font-bold uppercase tracking-wider mb-2">
                Xulosa
              </p>
              <p className="text-sm text-slate-700 leading-relaxed whitespace-pre-wrap">
                {session.summary}
              </p>
            </div>
          )}

          {/* Messages */}
          {session.messages.length > 0 && (
            <div>
              <p className="text-xs text-slate-500 font-bold uppercase tracking-wider mb-3">
                Agentogram xabarlari
              </p>
              <div className="space-y-2">
                {session.messages.map((msg, i) => (
                  <div
                    key={i}
                    className={`flex gap-3 ${
                      msg.role === "user" ? "flex-row-reverse" : ""
                    }`}
                  >
                    <div
                      className={`max-w-[75%] px-3 py-2 rounded-2xl text-sm leading-relaxed ${
                        msg.role === "user"
                          ? "bg-blue-100 text-slate-900 rounded-br-md"
                          : "bg-slate-100 text-slate-800 rounded-bl-md"
                      }`}
                    >
                      {msg.role !== "user" && (
                        <p className="text-[10px] font-bold text-slate-500 mb-0.5">
                          {msg.name}
                        </p>
                      )}
                      <p>{msg.text}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Tasks */}
          {session.tasks.length > 0 && (
            <div>
              <p className="text-xs text-slate-500 font-bold uppercase tracking-wider mb-3">
                Topshiriqlar ({session.tasks.length})
              </p>
              <div className="space-y-2">
                {session.tasks.map((task) => (
                  <div
                    key={task.id}
                    className="p-3 rounded-xl border border-slate-200 bg-white"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm font-medium text-slate-800 leading-snug">
                        {task.title}
                      </p>
                      <span
                        className={`shrink-0 text-[10px] px-2 py-0.5 rounded-full font-bold ${
                          PRIORITY_STYLES[task.priority] ?? ""
                        }`}
                      >
                        {PRIORITY_LABELS[task.priority] ?? task.priority}
                      </span>
                    </div>
                    {task.description && (
                      <p className="text-xs text-slate-500 mt-1 leading-relaxed">
                        {task.description}
                      </p>
                    )}
                    <p className="text-[11px] text-slate-400 mt-1.5">
                      Mas&apos;ul: {task.assignee_name}
                      {task.deadline && ` · Muddat: ${formatDate(task.deadline)}`}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {session.error_message && (
            <div className="p-4 rounded-xl bg-red-50 border border-red-100">
              <p className="text-xs text-red-600 font-bold uppercase tracking-wider mb-1">
                Xatolik
              </p>
              <p className="text-sm text-red-700">{session.error_message}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function HistoryView() {
  const [items, setItems] = useState<SessionListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedSession, setSelectedSession] = useState<Session | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  useEffect(() => {
    listSessions()
      .then((data) => {
        setItems(data);
        setError(null);
      })
      .catch(() => {
        setError("Seanslar tarixini yuklab bo'lmadi. Iltimos qayta urinib ko'ring.");
      })
      .finally(() => setLoading(false));
  }, []);

  const openSession = useCallback(async (id: string) => {
    setLoadingDetail(true);
    try {
      const s = await getSession(id);
      setSelectedSession(s);
      setDetailError(null);
    } catch {
      setDetailError("Seans tafsilotlarini yuklab bo'lmadi. Iltimos qayta urinib ko'ring.");
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-[40vh] text-slate-400 text-sm">
        Yuklanmoqda...
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center min-h-[40vh]">
        <div className="text-center space-y-3 max-w-sm px-4" role="alert">
          <p className="text-base font-semibold text-red-700">Xatolik</p>
          <p className="text-sm text-red-600">{error}</p>
        </div>
      </div>
    );
  }

  if (items.length === 0) {
    return (
      <div className="flex items-center justify-center min-h-[40vh]">
        <div className="text-center space-y-2">
          <p className="text-base font-semibold text-slate-700">
            Seanslar tarixi bo&apos;sh
          </p>
          <p className="text-sm text-slate-400">
            Birinchi seans yarating: ovoz yozing, chat yuboring yoki PDF yuklang.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-2xl mx-auto py-8 px-4 space-y-3">
      <h1 className="text-xl font-bold text-slate-900 mb-5">
        Seans tarixi
      </h1>

      {detailError && (
        <div className="p-4 rounded-xl bg-red-50 border border-red-100" role="alert">
          <p className="text-sm text-red-700">{detailError}</p>
        </div>
      )}

      {items.map((item) => (
        <button
          key={item.id}
          type="button"
          onClick={() => openSession(item.id)}
          disabled={loadingDetail}
          className="w-full text-left p-4 rounded-xl border border-slate-200 bg-white hover:border-blue-300 hover:shadow-md transition-all disabled:opacity-60 group"
        >
          <div className="flex items-start justify-between gap-3">
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 mb-1">
                <span className="text-xs font-bold text-slate-500 uppercase tracking-wider">
                  {SOURCE_LABELS[item.source_type] ?? item.source_type}
                </span>
                <span
                  className={`text-[10px] px-2 py-0.5 rounded-full font-bold ${
                    STATUS_STYLES[item.status] ?? "bg-slate-100 text-slate-600"
                  }`}
                >
                  {STATUS_LABELS[item.status] ?? item.status}
                </span>
              </div>
              {item.summary ? (
                <p className="text-sm text-slate-700 leading-snug line-clamp-2">
                  {item.summary}
                </p>
              ) : (
                <p className="text-sm text-slate-400 italic">Xulosa mavjud emas</p>
              )}
            </div>
            <div className="shrink-0 text-right">
              <p className="text-xs text-slate-400">{formatDate(item.created_at)}</p>
              {item.task_count > 0 && (
                <p className="text-[11px] text-blue-600 font-bold mt-1">
                  {item.task_count} ta topshiriq
                </p>
              )}
            </div>
          </div>
        </button>
      ))}

      {selectedSession && (
        <SessionDetail
          session={selectedSession}
          onClose={() => setSelectedSession(null)}
        />
      )}
    </div>
  );
}

// ─── Department structure modal ───────────────────────────────────────────────

function DeptModal({
  dept,
  onClose,
}: {
  dept: DeptStructure;
  onClose: () => void;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4">
      <div className="w-full max-w-lg max-h-[80vh] overflow-hidden rounded-2xl bg-white shadow-2xl flex flex-col">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200 bg-slate-50 shrink-0">
          <div>
            <p className="text-xs text-slate-500 font-medium uppercase tracking-wider">
              Bo&apos;lim tuzilmasi
            </p>
            <h2 className="text-base font-bold text-slate-900 mt-0.5">
              {dept.department.name}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Yopish"
            className="w-9 h-9 flex items-center justify-center rounded-lg text-slate-400 hover:text-slate-900 hover:bg-slate-100 transition-colors"
          >
            ✕
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-4">
          {/* Head */}
          {dept.head && (
            <div className="p-3 rounded-xl bg-blue-50 border border-blue-100">
              <p className="text-[10px] text-blue-600 font-bold uppercase tracking-wider mb-1">
                Bo&apos;lim boshlig&apos;i
              </p>
              <p className="text-sm font-semibold text-slate-800">
                {dept.head.full_name}
              </p>
              <p className="text-xs text-slate-500">{dept.head.role}</p>
            </div>
          )}

          {/* Members */}
          {dept.members.length > 0 && (
            <div>
              <p className="text-xs text-slate-500 font-bold uppercase tracking-wider mb-2">
                Xodimlar ({dept.members.length})
              </p>
              <div className="space-y-1.5">
                {dept.members.map((m: Member) => (
                  <div
                    key={m.id}
                    className="flex items-center justify-between px-3 py-2 rounded-lg border border-slate-100 bg-white"
                  >
                    <div>
                      <p className="text-sm font-medium text-slate-800">
                        {m.full_name}
                      </p>
                      <p className="text-xs text-slate-400">{m.role}</p>
                    </div>
                    <span className="text-[10px] text-slate-400 font-mono">
                      L{m.level}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Sub-departments */}
          {dept.children.length > 0 && (
            <div>
              <p className="text-xs text-slate-500 font-bold uppercase tracking-wider mb-2">
                Ichki bo&apos;limlar
              </p>
              <div className="flex flex-wrap gap-2">
                {dept.children.map((c) => (
                  <span
                    key={c.id}
                    className="text-xs px-2.5 py-1 rounded-full bg-slate-100 text-slate-600 font-medium"
                  >
                    {c.name}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ─── Main component ───────────────────────────────────────────────────────────

export default function VirtualOfficeClient({ view }: VirtualOfficeClientProps) {
  const hasPermission = useHasPermission("virtual_office:view");

  const [deptModal, setDeptModal] = useState<DeptStructure | null>(null);

  const openDept = useCallback(async (member: Member) => {
    if (!member.has_department_view || !member.department_id) return;
    try {
      const dept = await getDepartment(member.department_id);
      setDeptModal(dept);
    } catch {
      // ignore
    }
  }, []);

  if (!hasPermission) {
    return <AccessDenied />;
  }

  if (view === "history") {
    return (
      <>
        <HistoryView />
        {deptModal && (
          <DeptModal dept={deptModal} onClose={() => setDeptModal(null)} />
        )}
      </>
    );
  }

  // view === "office"
  return (
    <>
      <OfficePage />
      {deptModal && (
        <DeptModal dept={deptModal} onClose={() => setDeptModal(null)} />
      )}
    </>
  );
}
