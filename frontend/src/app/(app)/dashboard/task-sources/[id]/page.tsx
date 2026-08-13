"use client";

/**
 * Drill-down behind every cell of the dashboard's «Topshiriq manbalari» table.
 *
 * The route param is the source id, or the literal "none" for the «Boshqa»
 * row. `?bucket=` selects which counter was clicked; the bucket chips let the
 * reader switch without going back to the dashboard.
 *
 * The backend applies the same `bucket` definition the table counted with, so
 * the row count here always matches the number that was clicked.
 */

import { Suspense, use, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { tasksApi, taskSourcesApi } from "@hokimiyat/shared/api";
import type {
  Task,
  TaskAssignee,
  TaskSource,
  TaskSourceBucket,
} from "@hokimiyat/shared/types";

import { MSIcon } from "@/components/ui/ms-icon";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { TaskDrawer } from "@/components/tasks/TaskDrawer";
import { cn } from "@/lib/utils";
import { STATUS_CLASS, STATUS_LABEL, FLAG_CLASS, FLAG_LABEL } from "@/lib/taskStatus";
import { useAuthStore } from "@/store/authStore";

const CARD =
  "bg-card rounded-[20px] shadow-[0_12px_32px_-20px_rgba(20,24,60,.28)] border border-border/40";

const BUCKETS: { key: TaskSourceBucket; label: string; active: string }[] = [
  { key: "total", label: "Jami", active: "bg-[#396AFF] text-white" },
  { key: "completed", label: "Bajarilgan", active: "bg-[#059669] text-white" },
  { key: "in_review", label: "Tekshiruvda", active: "bg-[#D97706] text-white" },
  { key: "in_progress", label: "Jarayonda", active: "bg-[#2563EB] text-white" },
  { key: "new", label: "Yangi", active: "bg-[#7C3AED] text-white" },
  { key: "overdue", label: "Muddati o'tgan", active: "bg-[#BE123C] text-white" },
];

function isBucket(v: string | null): v is TaskSourceBucket {
  return !!v && BUCKETS.some((b) => b.key === v);
}

function initials(name?: string) {
  if (!name) return "—";
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
}

function fmtDate(iso?: string | null) {
  if (!iso) return "Muddatsiz";
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()} ${pad(
    d.getHours(),
  )}:${pad(d.getMinutes())}`;
}

export default function TaskSourceDetailRoutePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  // `useSearchParams` Suspense chegarasini talab qiladi (Next App Router).
  return (
    <Suspense fallback={<Skeleton className="m-4 sm:m-6 h-64 rounded-[20px]" />}>
      <TaskSourceDetailPage params={params} />
    </Suspense>
  );
}

function TaskSourceDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const router = useRouter();
  const search = useSearchParams();
  const me = useAuthStore((state) => state.user);
  const qc = useQueryClient();
  const [openTaskId, setOpenTaskId] = useState<string | null>(null);
  const [editingTask, setEditingTask] = useState<Task | null>(null);

  const bucketParam = search.get("bucket");
  const bucket: TaskSourceBucket = isBucket(bucketParam) ? bucketParam : "total";
  const unsourced = id === "none";

  const { data: sources } = useQuery({
    queryKey: ["task-sources"],
    queryFn: () => taskSourcesApi.list().then((r) => r.data as TaskSource[]),
    enabled: !unsourced,
  });

  const sourceName = unsourced
    ? "Boshqa"
    : (sources ?? []).find((s) => s.id === id)?.name ?? "Topshiriq manbaasi";

  const { data, isLoading } = useQuery({
    queryKey: ["tasks", "by-source", id, bucket],
    queryFn: () =>
      tasksApi
        .list({
          ...(unsourced ? { unsourced: true } : { source_id: id }),
          // `total` means "no bucket filter" — sending it would be a no-op
          // server-side, but leaving it out keeps the query string honest.
          ...(bucket === "total" ? {} : { bucket }),
          // The table counts with the caller's widest allowed scope; without
          // Dashboard ko'lami: o'zi hamda bo'ysunuvchilar yaratgan yoki
          // bajarayotgan topshiriqlar. Jadvaldagi son bilan aynan bir xil.
          scope: "dashboard",
          page_size: 200,
        })
        .then((r) => r.data.items as Task[]),
  });

  const tasks = useMemo(() => data ?? [], [data]);
  const deleteTask = useMutation({
    mutationFn: (taskId: string) => tasksApi.remove(taskId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      setOpenTaskId(null);
    },
  });

  const setBucket = (next: TaskSourceBucket) =>
    router.replace(`/dashboard/task-sources/${id}?bucket=${next}`);

  return (
    <div className="p-4 sm:p-6 space-y-4 sm:space-y-5">
      <div className="flex items-center gap-2 flex-wrap">
        <Link href="/dashboard">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <div className="flex-1 min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold truncate">{sourceName}</h1>
          <p className="text-xs text-muted-foreground mt-0.5">
            Manba bo&apos;yicha topshiriqlar ·{" "}
            <span className="font-medium text-foreground">
              {isLoading ? "…" : `${tasks.length} ta`}
            </span>
          </p>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {BUCKETS.map((b) => (
          <button
            key={b.key}
            type="button"
            onClick={() => setBucket(b.key)}
            className={cn(
              "rounded-full px-3.5 py-1.5 text-[12.5px] font-semibold transition-colors",
              bucket === b.key
                ? b.active
                : "bg-muted text-muted-foreground hover:bg-muted/70",
            )}
          >
            {b.label}
          </button>
        ))}
      </div>

      {isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-32 rounded-[20px]" />
          ))}
        </div>
      ) : tasks.length === 0 ? (
        <Card className={CARD}>
          <CardContent className="p-10 text-center">
            <MSIcon
              name="inbox"
              className="h-9 w-9 mx-auto text-muted-foreground/60 mb-2"
            />
            <p className="text-sm text-muted-foreground">
              Bu bo&apos;limda topshiriq yo&apos;q
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {tasks.map((t) => (
            <TaskDetailCard
              key={t.id}
              task={t}
              canManage={me?.role === "super_admin" || me?.id === t.creator_id}
              onOpen={() => setOpenTaskId(t.id)}
              onEdit={() => setEditingTask(t)}
              onDelete={() => {
                if (window.confirm(`“${t.title}” topshirig'ini o'chirasizmi?`)) {
                  deleteTask.mutate(t.id);
                }
              }}
            />
          ))}
        </div>
      )}
      {openTaskId && <TaskDrawer taskId={openTaskId} onClose={() => setOpenTaskId(null)} />}
      {editingTask && (
        <TaskEditDialog
          key={editingTask.id}
          task={editingTask}
          onClose={() => setEditingTask(null)}
        />
      )}
    </div>
  );
}

function TaskDetailCard({
  task,
  canManage,
  onOpen,
  onEdit,
  onDelete,
}: {
  task: Task;
  canManage: boolean;
  onOpen: () => void;
  onEdit: () => void;
  onDelete: () => void;
}) {
  const flags = task.active_flags ?? [];
  return (
    <Card className={CARD}>
      <CardContent className="p-5">
        <div className="flex items-start gap-3 flex-wrap">
          <button
            type="button"
            onClick={onOpen}
            className="flex-1 min-w-0 text-[15px] font-bold text-[#343C6A] dark:text-foreground hover:text-[#396AFF] hover:underline underline-offset-2"
          >
            {task.title}
          </button>
          <div className="flex items-center gap-1.5 flex-wrap shrink-0">
            {canManage && (
              <>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="h-8 w-8"
                  title="Tahrirlash"
                  aria-label="Tahrirlash"
                  onClick={onEdit}
                >
                  <MSIcon name="edit" className="h-4 w-4" />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="h-8 w-8 text-destructive hover:text-destructive"
                  title="O'chirish"
                  aria-label="O'chirish"
                  onClick={onDelete}
                >
                  <MSIcon name="delete" className="h-4 w-4" />
                </Button>
              </>
            )}
            <Badge className={cn("text-[11px]", STATUS_CLASS[task.status])}>
              {STATUS_LABEL[task.status]}
            </Badge>
            {flags.map((f) => (
              <Badge key={f} className={cn("text-[11px]", FLAG_CLASS[f])}>
                {FLAG_LABEL[f]}
              </Badge>
            ))}
          </div>
        </div>

        {task.description && (
          <p className="mt-2 text-[13px] leading-relaxed text-muted-foreground whitespace-pre-line line-clamp-4">
            {task.description}
          </p>
        )}

        <div className="mt-3 flex items-center gap-1.5 text-[12.5px]">
          <MSIcon
            name="event"
            className="h-[15px] w-[15px] text-muted-foreground"
          />
          <span className="text-muted-foreground">Muddat:</span>
          <span className="font-semibold text-[#343C6A] dark:text-foreground">
            {fmtDate(task.deadline)}
          </span>
        </div>

        {(task.telegram_delivery_count ?? 0) > 0 && (
          <div className="mt-2 flex items-center gap-1.5 text-[12.5px]">
            <MSIcon name="send" className="h-[15px] w-[15px] text-[#229ED9]" />
            <span className="text-muted-foreground">Telegram eslatma/ogohlantirish:</span>
            <span className="font-semibold text-[#229ED9]">
              {task.telegram_delivery_count} marta
            </span>
          </div>
        )}

        <div className="mt-3.5 border-t border-border/50 pt-3">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground mb-2">
            Bajaruvchi{task.assignees.length > 1 ? "lar" : ""}
          </p>
          {task.assignees.length === 0 ? (
            <p className="text-xs text-muted-foreground">Tayinlanmagan</p>
          ) : (
            <div className="flex flex-wrap gap-2.5">
              {task.assignees.map((a) => (
                <AssigneeChip key={a.user_id} assignee={a} />
              ))}
            </div>
          )}
        </div>
        {(task.supervisors?.length ?? 0) > 0 && (
          <div className="mt-3 border-t border-border/50 pt-3">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground mb-2">Nazoratchilar</p>
            <div className="flex flex-wrap gap-2.5">{task.supervisors!.map((person) => <AssigneeChip key={person.user_id} assignee={person} />)}</div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function toLocalDatetime(iso?: string) {
  if (!iso) return "";
  const date = new Date(iso);
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

function TaskEditDialog({ task, onClose }: { task: Task; onClose: () => void }) {
  const qc = useQueryClient();
  const [title, setTitle] = useState(task.title);
  const [description, setDescription] = useState(task.description ?? "");
  const [deadline, setDeadline] = useState(toLocalDatetime(task.deadline));
  const [priority, setPriority] = useState(task.priority);
  const mutation = useMutation({
    mutationFn: () => tasksApi.update(task.id, {
      title: title.trim(),
      description: description.trim() || undefined,
      deadline: deadline ? new Date(deadline).toISOString() : undefined,
      priority,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["task", task.id] });
      onClose();
    },
  });
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader><DialogTitle>Topshiriqni tahrirlash</DialogTitle></DialogHeader>
        <div className="space-y-3">
          <div><Label htmlFor="task-title">Nomi</Label><Input id="task-title" value={title} onChange={(event) => setTitle(event.target.value)} /></div>
          <div><Label htmlFor="task-description">Tavsif</Label><Textarea id="task-description" value={description} onChange={(event) => setDescription(event.target.value)} /></div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div><Label htmlFor="task-deadline">Muddat</Label><Input id="task-deadline" type="datetime-local" value={deadline} onChange={(event) => setDeadline(event.target.value)} /></div>
            <div><Label htmlFor="task-priority">Muhimlik</Label><select id="task-priority" value={priority} onChange={(event) => setPriority(event.target.value as Task["priority"])} className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm"><option value="high">Yuqori</option><option value="medium">O'rta</option><option value="low">Past</option></select></div>
          </div>
          {mutation.isError && <p className="text-sm text-destructive">Saqlab bo'lmadi. Qayta urinib ko'ring.</p>}
        </div>
        <DialogFooter><Button variant="outline" onClick={onClose}>Bekor qilish</Button><Button disabled={!title.trim() || mutation.isPending} onClick={() => mutation.mutate()}>Saqlash</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function AssigneeChip({ assignee }: { assignee: TaskAssignee }) {
  return (
    <div className="flex items-center gap-2.5 rounded-[12px] bg-muted/40 px-3 py-2 min-w-0">
      <div className="h-9 w-9 shrink-0 overflow-hidden rounded-full bg-[linear-gradient(135deg,#16DBCC,#396AFF)] text-white flex items-center justify-center text-[12px] font-bold">
        {assignee.avatar_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={assignee.avatar_url}
            alt=""
            className="h-full w-full object-cover"
          />
        ) : (
          initials(assignee.full_name)
        )}
      </div>
      <div className="min-w-0">
        <div className="flex items-center gap-1.5">
          <span className="text-[13px] font-semibold text-[#343C6A] dark:text-foreground truncate">
            {assignee.full_name}
          </span>
          {assignee.is_responsible && (
            <span className="shrink-0 rounded-full bg-[#396AFF]/15 px-1.5 py-px text-[9.5px] font-bold uppercase text-[#396AFF]">
              Mas&apos;ul
            </span>
          )}
        </div>
        <div className="text-[11px] text-muted-foreground truncate">
          {[assignee.job_title, assignee.department_name]
            .filter(Boolean)
            .join(" · ") || "Lavozim ko'rsatilmagan"}
        </div>
      </div>
    </div>
  );
}
