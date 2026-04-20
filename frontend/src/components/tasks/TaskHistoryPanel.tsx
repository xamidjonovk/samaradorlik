"use client";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { tasksApi } from "@hokimiyat/shared/api";
import type { TaskHistoryEntry } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { TaskHistoryGrantsDialog } from "./TaskHistoryGrantsDialog";

const ACTION_LABEL: Record<string, string> = {
  created: "Yaratildi",
  updated: "Yangilandi",
  status_changed: "Holat o'zgardi",
  assignees_updated: "Ijrochilar o'zgardi",
  deadline_updated: "Muddat o'zgardi",
  deleted: "O'chirildi",
  history_grant_added: "Tarixga kirish berildi",
  history_grant_revoked: "Tarixga kirish bekor qilindi",
};

const FIELD_LABEL: Record<string, string> = {
  title: "Sarlavha",
  description: "Tavsif",
  priority: "Prioritet",
  status: "Holat",
  type: "Turi",
  deadline: "Muddat",
  proposed_deadline: "Taklif etilgan muddat",
  overdue_reason: "Kechikish sababi",
  tags: "Teglar",
  department_id: "Bo'lim",
  assignee_ids: "Ijrochilar",
  responsible_assignee_id: "Mas'ul",
  comment: "Izoh",
  grantee_type: "Huquq turi",
  grantee_id: "Huquq egasi",
};

const STATUS_LABEL: Record<string, string> = {
  created: "Yaratildi",
  assigned: "Yangi",
  in_progress: "Jarayonda",
  blocker: "Bloker",
  review: "Tekshirish",
  overdue: "Kechikdi",
  done: "Bajarildi",
  archived: "Arxiv",
};

const PRIORITY_LABEL: Record<string, string> = {
  high: "Yuqori",
  medium: "O'rta",
  low: "Past",
};

function translateValue(field: string, v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (field === "status" && typeof v === "string") return STATUS_LABEL[v] ?? v;
  if (field === "priority" && typeof v === "string") return PRIORITY_LABEL[v] ?? v;
  return formatValue(v);
}

function formatValue(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "string") return v;
  if (typeof v === "number" || typeof v === "boolean") return String(v);
  if (Array.isArray(v)) return v.map(formatValue).join(", ") || "—";
  return JSON.stringify(v);
}

function diffFields(
  oldData: Record<string, unknown> | null | undefined,
  newData: Record<string, unknown> | null | undefined,
): Array<{ field: string; before: unknown; after: unknown }> {
  const keys = new Set<string>([
    ...Object.keys(oldData ?? {}),
    ...Object.keys(newData ?? {}),
  ]);
  const rows: Array<{ field: string; before: unknown; after: unknown }> = [];
  for (const k of keys) {
    const before = oldData?.[k];
    const after = newData?.[k];
    if (JSON.stringify(before) === JSON.stringify(after)) continue;
    rows.push({ field: k, before, after });
  }
  return rows;
}

export function TaskHistoryPanel({ taskId }: { taskId: string }) {
  const [grantsOpen, setGrantsOpen] = useState(false);

  const { data: canView } = useQuery({
    queryKey: ["task", taskId, "history-can-view"],
    queryFn: () =>
      tasksApi
        .historyCanView(taskId)
        .then((r) => r.data as { can_view: boolean; is_admin: boolean }),
  });
  const isSuperAdmin = canView?.is_admin === true;

  const { data: history, isLoading, error } = useQuery({
    queryKey: ["task", taskId, "history"],
    queryFn: () =>
      tasksApi.history(taskId).then((r) => r.data as TaskHistoryEntry[]),
  });

  const errMsg = useMemo(() => {
    if (!error) return null;
    const detail = (error as { response?: { status?: number; data?: { detail?: string } } })
      .response;
    if (detail?.status === 403) return "Sizda tarixni ko'rish huquqi yo'q.";
    return detail?.data?.detail ?? "Xatolik";
  }, [error]);

  return (
    <div className="space-y-3">
      {isSuperAdmin && (
        <div className="flex justify-end">
          <Button
            size="sm"
            variant="outline"
            className="gap-1"
            onClick={() => setGrantsOpen(true)}
          >
            <ShieldCheck className="h-4 w-4" /> Kirishni boshqarish
          </Button>
        </div>
      )}

      {isLoading && (
        <div className="space-y-2">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      )}

      {errMsg && (
        <p className="text-sm text-destructive bg-destructive/10 border border-destructive/30 rounded px-3 py-2">
          {errMsg}
        </p>
      )}

      {!isLoading && !errMsg && history && history.length === 0 && (
        <p className="text-sm text-muted-foreground">Tarix bo'sh.</p>
      )}

      {!errMsg && history && history.length > 0 && (
        <ol className="space-y-2">
          {history.map((e) => {
            const rows = diffFields(e.old_data, e.new_data);
            return (
              <li
                key={e.id}
                className="border rounded-md px-3 py-2 text-sm space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <span className="font-medium">
                    {ACTION_LABEL[e.action] ?? e.action}
                  </span>
                  <span className="text-xs text-muted-foreground font-mono">
                    {new Date(e.created_at).toLocaleString("uz-UZ", {
                      dateStyle: "short",
                      timeStyle: "short",
                    })}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground">
                  {e.user_email ?? "Tizim"}
                </p>
                {rows.length > 0 && (
                  <ul className="text-xs space-y-0.5">
                    {rows.map((r) => (
                      <li key={r.field} className="flex gap-2 items-start">
                        <span className="font-semibold min-w-[7rem]">
                          {FIELD_LABEL[r.field] ?? r.field}:
                        </span>
                        <span className="text-destructive line-through break-all">
                          {translateValue(r.field, r.before)}
                        </span>
                        <span className="text-muted-foreground">→</span>
                        <span className="text-emerald-700 break-all">
                          {translateValue(r.field, r.after)}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            );
          })}
        </ol>
      )}

      {isSuperAdmin && (
        <TaskHistoryGrantsDialog
          taskId={taskId}
          open={grantsOpen}
          onOpenChange={setGrantsOpen}
        />
      )}
    </div>
  );
}
