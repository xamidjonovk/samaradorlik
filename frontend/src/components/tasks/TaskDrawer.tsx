"use client";
import { useEffect, useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { api, tasksApi } from "@/lib/api";
import type { Task, TaskStatus, TaskPriority, TaskType } from "@/types";

const STATUS_TRANSITIONS: Record<TaskStatus, TaskStatus[]> = {
  created: ["assigned"],
  assigned: ["in_progress", "overdue"],
  in_progress: ["blocker", "review", "overdue"],
  blocker: ["in_progress"],
  review: ["done", "in_progress"],
  overdue: ["in_progress", "archived"],
  done: ["archived"],
  archived: [],
};

const STATUS_LABEL: Record<TaskStatus, string> = {
  created: "Yaratildi",
  assigned: "Yangi",
  in_progress: "Jarayonda",
  blocker: "Bloker",
  review: "Tekshirish",
  overdue: "Kechikdi",
  done: "Bajarildi",
  archived: "Arxiv",
};

const STATUS_COLOR: Record<TaskStatus, string> = {
  created: "bg-slate-100 text-slate-700",
  assigned: "bg-slate-200 text-slate-800",
  in_progress: "bg-orange-100 text-orange-700",
  blocker: "bg-red-100 text-red-700",
  review: "bg-purple-100 text-purple-700",
  overdue: "bg-red-200 text-red-800",
  done: "bg-green-100 text-green-700",
  archived: "bg-slate-50 text-slate-500",
};

const PRIORITY_LABEL: Record<TaskPriority, string> = {
  high: "Yuqori",
  medium: "O'rta",
  low: "Past",
};

const PRIORITY_COLOR: Record<TaskPriority, string> = {
  high: "bg-red-100 text-red-700",
  medium: "bg-yellow-100 text-yellow-700",
  low: "bg-green-100 text-green-700",
};

const TYPE_LABEL: Record<TaskType, string> = {
  simple: "Oddiy",
  linked: "Bog'liq",
  recurring: "Takrorlanuvchi",
  urgent: "Tezkor",
  team: "Jamoaviy",
};

export function TaskDrawer({ taskId, onClose }: { taskId: string; onClose: () => void }) {
  const qc = useQueryClient();
  const [overdueReason, setOverdueReason] = useState("");
  const [showOverduePrompt, setShowOverduePrompt] = useState<TaskStatus | null>(null);
  const [mutationError, setMutationError] = useState<string | null>(null);

  const { data: task, isLoading } = useQuery({
    queryKey: ["task", taskId],
    queryFn: () => tasksApi.get(taskId).then((r) => r.data as Task),
  });

  const statusMutation = useMutation({
    mutationFn: (args: { status: TaskStatus; overdue_reason?: string }) =>
      tasksApi.updateStatus(taskId, args.status, undefined),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["task", taskId] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
      setShowOverduePrompt(null);
      setOverdueReason("");
      setMutationError(null);
    },
    onError: (err: unknown) => {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setMutationError(detail ?? "Xatolik");
    },
  });

  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", handleEsc);
    return () => window.removeEventListener("keydown", handleEsc);
  }, [onClose]);

  function onTransition(next: TaskStatus) {
    setMutationError(null);
    if (next === "overdue") {
      setShowOverduePrompt(next);
      return;
    }
    statusMutation.mutate({ status: next });
  }

  async function submitOverdue() {
    if (!showOverduePrompt || overdueReason.trim().length < 3) return;
    try {
      await api.post(`/tasks/${taskId}/status`, {
        status: showOverduePrompt,
        overdue_reason: overdueReason.trim(),
      });
      qc.invalidateQueries({ queryKey: ["task", taskId] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
      setShowOverduePrompt(null);
      setOverdueReason("");
      setMutationError(null);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setMutationError(detail ?? "Xatolik");
    }
  }

  const deadline = task?.deadline ? new Date(task.deadline) : null;
  const isOverdue = deadline && deadline < new Date() && task?.status !== "done";
  const nextStatuses = task ? STATUS_TRANSITIONS[task.status] : [];

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      {/* Backdrop */}
      <div className="flex-1 bg-black/40" onClick={onClose} />

      {/* Drawer */}
      <aside className="w-full max-w-lg bg-white shadow-2xl h-full overflow-y-auto">
        {isLoading && (
          <div className="flex items-center justify-center h-full">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-orange-500" />
          </div>
        )}

        {task && (
          <>
            {/* Header */}
            <div className="sticky top-0 bg-white border-b border-slate-100 px-6 py-4 flex items-start justify-between gap-3">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 mb-2 flex-wrap">
                  <span className={`text-xs font-semibold px-2 py-0.5 rounded ${STATUS_COLOR[task.status]}`}>
                    {STATUS_LABEL[task.status]}
                  </span>
                  <span className={`text-xs font-semibold px-2 py-0.5 rounded ${PRIORITY_COLOR[task.priority]}`}>
                    {PRIORITY_LABEL[task.priority]}
                  </span>
                  <span className="text-xs text-slate-500 px-2 py-0.5 bg-slate-100 rounded">
                    {TYPE_LABEL[task.type]}
                  </span>
                </div>
                <h2 className="text-lg font-semibold text-slate-800 leading-snug">{task.title}</h2>
              </div>
              <button
                onClick={onClose}
                className="text-slate-400 hover:text-slate-600 text-2xl leading-none -mt-1"
              >
                ×
              </button>
            </div>

            {/* Body */}
            <div className="px-6 py-5 space-y-5">
              {/* Description */}
              {task.description && (
                <section>
                  <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1.5">
                    Tavsif
                  </h3>
                  <p className="text-sm text-slate-700 whitespace-pre-wrap">{task.description}</p>
                </section>
              )}

              {/* Deadline + blocker */}
              <section className="grid grid-cols-2 gap-3">
                <div>
                  <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1.5">
                    Deadline
                  </h3>
                  {deadline ? (
                    <p className={`text-sm font-mono ${isOverdue ? "text-red-600 font-bold" : "text-slate-700"}`}>
                      {deadline.toLocaleString("uz-UZ", {
                        day: "numeric",
                        month: "short",
                        year: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                      {isOverdue && <span className="ml-1">⚠</span>}
                    </p>
                  ) : (
                    <p className="text-sm text-slate-400">—</p>
                  )}
                </div>
                <div>
                  <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1.5">
                    Blokerlar
                  </h3>
                  <p className="text-sm text-slate-700">
                    {task.active_blocker_count > 0 ? (
                      <span className="text-red-600 font-semibold">🚧 {task.active_blocker_count} faol</span>
                    ) : (
                      <span className="text-slate-400">—</span>
                    )}
                  </p>
                </div>
              </section>

              {/* Overdue reason */}
              {task.overdue_reason && (
                <section>
                  <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1.5">
                    Kechikish sababi
                  </h3>
                  <p className="text-sm text-slate-700 bg-red-50 border border-red-100 rounded px-3 py-2">
                    {task.overdue_reason}
                  </p>
                </section>
              )}

              {/* Tags */}
              {task.tags.length > 0 && (
                <section>
                  <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-1.5">
                    Teglar
                  </h3>
                  <div className="flex gap-1.5 flex-wrap">
                    {task.tags.map((tag) => (
                      <span key={tag} className="text-xs bg-slate-100 text-slate-600 px-2 py-0.5 rounded">
                        {tag}
                      </span>
                    ))}
                  </div>
                </section>
              )}

              {/* Assignees */}
              <section>
                <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-2">
                  Ijrochilar ({task.assignees.length})
                </h3>
                <div className="space-y-1.5">
                  {task.assignees.map((a) => (
                    <div
                      key={a.user_id}
                      className="flex items-center gap-2 px-2 py-1.5 border border-slate-100 rounded"
                    >
                      <div className="w-7 h-7 rounded-full bg-blue-500 text-white text-xs font-semibold flex items-center justify-center">
                        {a.full_name[0]}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm text-slate-700 truncate">{a.full_name}</p>
                        <p className="text-xs text-slate-400 truncate">{a.email}</p>
                      </div>
                      {a.is_responsible && (
                        <span className="text-xs bg-orange-100 text-orange-600 px-1.5 py-0.5 rounded">
                          Mas'ul
                        </span>
                      )}
                      <span className={`text-xs px-1.5 py-0.5 rounded ${STATUS_COLOR[a.status]}`}>
                        {STATUS_LABEL[a.status]}
                      </span>
                    </div>
                  ))}
                </div>
              </section>

              {/* Meta */}
              <section className="text-xs text-slate-400 pt-3 border-t border-slate-100">
                <p>
                  Yaratildi: {new Date(task.created_at).toLocaleString("uz-UZ", { dateStyle: "short", timeStyle: "short" })}
                </p>
                {task.completed_at && (
                  <p>
                    Bajarilgan: {new Date(task.completed_at).toLocaleString("uz-UZ", { dateStyle: "short", timeStyle: "short" })}
                  </p>
                )}
              </section>
            </div>

            {/* Status actions */}
            {nextStatuses.length > 0 && (
              <div className="sticky bottom-0 bg-white border-t border-slate-100 px-6 py-4">
                <h3 className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-2">
                  Holatni o'zgartirish
                </h3>

                {showOverduePrompt ? (
                  <div className="space-y-2">
                    <label className="block text-xs text-slate-600">
                      Kechikish sababi (majburiy)
                    </label>
                    <textarea
                      value={overdueReason}
                      onChange={(e) => setOverdueReason(e.target.value)}
                      rows={2}
                      placeholder="Masalan: Boshqa bo'limdan ma'lumot kutildi"
                      className="w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-orange-400 focus:outline-none focus:ring-1 focus:ring-orange-300"
                    />
                    <div className="flex gap-2">
                      <button
                        onClick={() => { setShowOverduePrompt(null); setOverdueReason(""); setMutationError(null); }}
                        className="flex-1 px-3 py-2 text-sm text-slate-600 hover:bg-slate-100 rounded"
                      >
                        Bekor
                      </button>
                      <button
                        onClick={submitOverdue}
                        disabled={overdueReason.trim().length < 3 || statusMutation.isPending}
                        className="flex-1 px-3 py-2 bg-red-500 hover:bg-red-600 disabled:opacity-50 text-white text-sm rounded"
                      >
                        Tasdiqlash
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="flex gap-2 flex-wrap">
                    {nextStatuses.map((s) => (
                      <button
                        key={s}
                        onClick={() => onTransition(s)}
                        disabled={statusMutation.isPending}
                        className={`px-3 py-1.5 text-xs font-medium rounded border transition-colors disabled:opacity-50 ${STATUS_COLOR[s]} border-transparent hover:border-slate-300`}
                      >
                        → {STATUS_LABEL[s]}
                      </button>
                    ))}
                  </div>
                )}

                {mutationError && (
                  <p className="text-xs text-red-600 mt-2 bg-red-50 border border-red-200 rounded px-2 py-1">
                    {mutationError}
                  </p>
                )}
              </div>
            )}
          </>
        )}
      </aside>
    </div>
  );
}
