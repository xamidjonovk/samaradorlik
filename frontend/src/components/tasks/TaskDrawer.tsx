"use client";
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertOctagon, ArrowRight } from "lucide-react";
import { api, calendarApi, tasksApi } from "@hokimiyat/shared/api";
import type { Holiday, Task, TaskStatus, TaskPriority, TaskType, WorkConfig } from "@hokimiyat/shared/types";
import { TaskHistoryPanel } from "./TaskHistoryPanel";
import {
  DEFAULT_WORK_CONFIG,
  businessDaysUntil,
  indexHolidays,
} from "@/lib/businessCalendar";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetFooter,
} from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { STATUS_TRANSITIONS } from "@/lib/taskTransitions";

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

type NotifyOutcome = NonNullable<Task["assignees"][number]["notification_outcome"]>;

const NOTIFY_LABEL: Record<NotifyOutcome, string> = {
  pending: "Kutilmoqda",
  sent: "Yetkazildi",
  partial: "Qisman",
  failed: "Xato",
  skipped: "O'tkazib yuborildi",
  no_devices: "Qurilma yo'q",
};

const NOTIFY_CLASS: Record<NotifyOutcome, string> = {
  pending: "bg-slate-100 text-slate-600 hover:bg-slate-100",
  sent: "bg-emerald-100 text-emerald-700 hover:bg-emerald-100",
  partial: "bg-amber-100 text-amber-700 hover:bg-amber-100",
  failed: "bg-destructive/15 text-destructive hover:bg-destructive/15",
  skipped: "bg-slate-200 text-slate-700 hover:bg-slate-200",
  no_devices: "bg-amber-100 text-amber-700 hover:bg-amber-100",
};

const STATUS_CLASS: Record<TaskStatus, string> = {
  created: "bg-slate-100 text-slate-700 hover:bg-slate-100",
  assigned: "bg-slate-200 text-slate-800 hover:bg-slate-200",
  in_progress: "bg-primary/15 text-primary hover:bg-primary/15",
  blocker: "bg-destructive/15 text-destructive hover:bg-destructive/15",
  review: "bg-purple-100 text-purple-700 hover:bg-purple-100",
  overdue: "bg-destructive/25 text-destructive hover:bg-destructive/25",
  done: "bg-emerald-100 text-emerald-700 hover:bg-emerald-100",
  archived: "bg-slate-50 text-slate-500 hover:bg-slate-50",
};

const PRIORITY_LABEL: Record<TaskPriority, string> = {
  high: "Yuqori",
  medium: "O'rta",
  low: "Past",
};

const PRIORITY_CLASS: Record<TaskPriority, string> = {
  high: "bg-destructive/15 text-destructive hover:bg-destructive/15",
  medium: "bg-yellow-100 text-yellow-700 hover:bg-yellow-100",
  low: "bg-emerald-100 text-emerald-700 hover:bg-emerald-100",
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
  const [tab, setTab] = useState<"details" | "history">("details");

  const { data: task, isLoading } = useQuery({
    queryKey: ["task", taskId],
    queryFn: () => tasksApi.get(taskId).then((r) => r.data as Task),
  });

  const { data: canViewData } = useQuery({
    queryKey: ["task", taskId, "history-can-view"],
    queryFn: () =>
      tasksApi
        .historyCanView(taskId)
        .then((r) => r.data as { can_view: boolean; is_admin: boolean }),
  });
  const showHistoryTab = canViewData?.can_view === true;

  const taskDeptId = task?.department_id;
  const { data: workCfg } = useQuery({
    queryKey: ["calendar", "work-config", taskDeptId ?? null],
    queryFn: () =>
      calendarApi.workConfig(taskDeptId).then((r) => r.data as WorkConfig),
    staleTime: 5 * 60 * 1000,
    enabled: !!task,
  });
  const { data: holidays } = useQuery({
    queryKey: ["calendar", "holidays", taskDeptId ?? null],
    queryFn: () =>
      calendarApi.holidays(taskDeptId).then((r) => r.data as Holiday[]),
    staleTime: 5 * 60 * 1000,
    enabled: !!task,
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

  function onTransition(next: TaskStatus) {
    setMutationError(null);
    // TZ §5: reason required when entering or leaving overdue
    if (next === "overdue" || task?.status === "overdue") {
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

  const holIdx = indexHolidays(holidays ?? []);
  const cfgEffective = workCfg ?? DEFAULT_WORK_CONFIG;
  const businessDaysLeft =
    deadline && !isOverdue && task?.status !== "done"
      ? businessDaysUntil(deadline, cfgEffective, holIdx)
      : null;

  return (
    <Sheet open onOpenChange={(v) => !v && onClose()}>
      <SheetContent className="w-full sm:max-w-lg p-0 flex flex-col">
        {!task && (
          <SheetHeader className="sr-only">
            <SheetTitle>Topshiriq</SheetTitle>
          </SheetHeader>
        )}
        {isLoading && (
          <div className="p-6 space-y-3">
            <Skeleton className="h-6 w-32" />
            <Skeleton className="h-8 w-full" />
            <Skeleton className="h-40 w-full" />
          </div>
        )}

        {task && (
          <>
            <SheetHeader className="px-4 sm:px-6 py-4 border-b space-y-2">
              <div className="flex items-center gap-2 flex-wrap">
                <Badge variant="secondary" className={STATUS_CLASS[task.status]}>
                  {STATUS_LABEL[task.status]}
                </Badge>
                <Badge variant="secondary" className={PRIORITY_CLASS[task.priority]}>
                  {PRIORITY_LABEL[task.priority]}
                </Badge>
                <Badge variant="outline">{TYPE_LABEL[task.type]}</Badge>
              </div>
              <SheetTitle className="text-lg leading-snug text-left">{task.title}</SheetTitle>
              {showHistoryTab && (
                <div className="flex gap-1 border-b -mx-4 sm:-mx-6 px-4 sm:px-6 pt-2">
                  <button
                    type="button"
                    onClick={() => setTab("details")}
                    className={cn(
                      "px-3 py-1.5 text-sm font-medium border-b-2 -mb-px transition-colors",
                      tab === "details"
                        ? "border-primary text-primary"
                        : "border-transparent text-muted-foreground hover:text-foreground",
                    )}
                  >
                    Tafsilotlar
                  </button>
                  <button
                    type="button"
                    onClick={() => setTab("history")}
                    className={cn(
                      "px-3 py-1.5 text-sm font-medium border-b-2 -mb-px transition-colors",
                      tab === "history"
                        ? "border-primary text-primary"
                        : "border-transparent text-muted-foreground hover:text-foreground",
                    )}
                  >
                    Tarix
                  </button>
                </div>
              )}
            </SheetHeader>

            {tab === "history" && showHistoryTab ? (
              <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-4 sm:py-5">
                <TaskHistoryPanel taskId={taskId} />
              </div>
            ) : (
            <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-4 sm:py-5 space-y-5">
              {task.description && (
                <section>
                  <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                    Tavsif
                  </h3>
                  <p className="text-sm whitespace-pre-wrap">{task.description}</p>
                </section>
              )}

              <section className="grid grid-cols-2 gap-3">
                <div>
                  <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                    Deadline
                  </h3>
                  {deadline ? (
                    <p
                      className={cn(
                        "text-sm font-mono",
                        isOverdue ? "text-destructive font-bold" : ""
                      )}
                    >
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
                    <p className="text-sm text-muted-foreground">—</p>
                  )}
                  {businessDaysLeft !== null && (
                    <p className="text-[11px] text-muted-foreground mt-0.5">
                      {businessDaysLeft} ish kuni qoldi (dam olishlar hisobga olinmaydi)
                    </p>
                  )}
                </div>
                <div>
                  <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                    Blokerlar
                  </h3>
                  <p className="text-sm">
                    {task.active_blocker_count > 0 ? (
                      <span className="text-destructive font-semibold flex items-center gap-1">
                        <AlertOctagon className="h-4 w-4" /> {task.active_blocker_count} faol
                      </span>
                    ) : (
                      <span className="text-muted-foreground">—</span>
                    )}
                  </p>
                </div>
              </section>

              {task.overdue_reason && (
                <section>
                  <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                    Kechikish sababi
                  </h3>
                  <p className="text-sm bg-destructive/10 border border-destructive/20 rounded px-3 py-2">
                    {task.overdue_reason}
                  </p>
                </section>
              )}

              {task.tags.length > 0 && (
                <section>
                  <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                    Teglar
                  </h3>
                  <div className="flex gap-1.5 flex-wrap">
                    {task.tags.map((tag) => (
                      <Badge key={tag} variant="secondary" className="font-normal">
                        {tag}
                      </Badge>
                    ))}
                  </div>
                </section>
              )}

              <section>
                <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-2">
                  Ijrochilar ({task.assignees.length})
                </h3>
                <div className="space-y-1.5">
                  {task.assignees.map((a) => (
                    <div
                      key={a.user_id}
                      className="flex items-center gap-2 px-2 py-1.5 border rounded-md"
                    >
                      <div className="w-7 h-7 rounded-full bg-blue-500 text-white text-xs font-semibold flex items-center justify-center shrink-0">
                        {a.full_name[0]}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm truncate">{a.full_name}</p>
                        <p className="text-xs text-muted-foreground truncate">{a.email}</p>
                        <p className="text-[10px] text-muted-foreground truncate mt-0.5">
                          Bildirishnoma: {NOTIFY_LABEL[a.notification_outcome ?? "pending"]}
                          {a.notification_skip_reason
                            ? ` (${a.notification_skip_reason})`
                            : ""}
                        </p>
                      </div>
                      {a.is_responsible && (
                        <Badge variant="secondary" className="bg-primary/15 text-primary hover:bg-primary/15">
                          Mas'ul
                        </Badge>
                      )}
                      <Badge
                        variant="secondary"
                        className={NOTIFY_CLASS[a.notification_outcome ?? "pending"]}
                      >
                        {NOTIFY_LABEL[a.notification_outcome ?? "pending"]}
                      </Badge>
                      <Badge variant="secondary" className={STATUS_CLASS[a.status]}>
                        {STATUS_LABEL[a.status]}
                      </Badge>
                    </div>
                  ))}
                </div>
              </section>

              <Separator />
              <section className="text-xs text-muted-foreground">
                <p>
                  Yaratildi:{" "}
                  {new Date(task.created_at).toLocaleString("uz-UZ", {
                    dateStyle: "short",
                    timeStyle: "short",
                  })}
                </p>
                {task.completed_at && (
                  <p>
                    Bajarilgan:{" "}
                    {new Date(task.completed_at).toLocaleString("uz-UZ", {
                      dateStyle: "short",
                      timeStyle: "short",
                    })}
                  </p>
                )}
              </section>
            </div>
            )}

            {tab === "details" && nextStatuses.length > 0 && (
              <SheetFooter className="px-4 sm:px-6 py-4 border-t flex-col items-stretch gap-2 sm:flex-col sm:space-x-0">
                <h3 className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                  Holatni o'zgartirish
                </h3>

                {showOverduePrompt ? (
                  <div className="space-y-2">
                    <Label htmlFor="overdue-reason" className="text-xs">
                      Kechikish sababi (majburiy)
                    </Label>
                    <Textarea
                      id="overdue-reason"
                      value={overdueReason}
                      onChange={(e) => setOverdueReason(e.target.value)}
                      rows={2}
                      placeholder="Masalan: Boshqa bo'limdan ma'lumot kutildi"
                    />
                    <div className="flex gap-2">
                      <Button
                        variant="ghost"
                        className="flex-1"
                        onClick={() => {
                          setShowOverduePrompt(null);
                          setOverdueReason("");
                          setMutationError(null);
                        }}
                      >
                        Bekor
                      </Button>
                      <Button
                        variant="destructive"
                        className="flex-1"
                        disabled={overdueReason.trim().length < 3 || statusMutation.isPending}
                        onClick={submitOverdue}
                      >
                        Tasdiqlash
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="flex gap-2 flex-wrap">
                    {nextStatuses.map((s) => (
                      <Button
                        key={s}
                        variant="outline"
                        disabled={statusMutation.isPending}
                        onClick={() => onTransition(s)}
                        className={cn("gap-1 min-h-11 flex-1 sm:flex-none", STATUS_CLASS[s])}
                      >
                        <ArrowRight className="h-3 w-3" />
                        {STATUS_LABEL[s]}
                      </Button>
                    ))}
                  </div>
                )}

                {mutationError && (
                  <p className="text-xs text-destructive bg-destructive/10 border border-destructive/30 rounded px-2 py-1">
                    {mutationError}
                  </p>
                )}
              </SheetFooter>
            )}
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}
