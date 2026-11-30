"use client";
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { tasksApi, calendarApi, taskFlowApi } from "@hokimiyat/shared/api";
import type {
  DescendantTaskResponse,
  Holiday,
  Task,
  TaskAncestor,
  TaskApproval,
  TaskCascadePreviewItem,
  TaskDescendant,
  TaskFile,
  TaskFlagType,
  TaskPriority,
  TaskResponse,
  TaskStatus,
  TaskType,
  User,
  WorkConfig,
} from "@hokimiyat/shared/types";
import { useAuthStore } from "@/store/authStore";
import { TaskHistoryPanel } from "./TaskHistoryPanel";
import { CommentThread } from "./CommentThread";
import { CreateTaskForm } from "./CreateTaskForm";
import { TaskReviewDialog } from "./TaskReviewDialog";
import { TaskResponseProblemSection } from "@/components/problems/TaskResponseProblemSection";
import {
  DEFAULT_WORK_CONFIG,
  businessDaysUntil,
  indexHolidays,
  formatUzDate,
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
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { cn } from "@/lib/utils";
import { STATUS_TRANSITIONS } from "@/lib/taskTransitions";
import {
  FLAG_CLASS,
  FLAG_LABEL,
  STATUS_CLASS,
  STATUS_LABEL,
  canCancelTask,
} from "@/lib/taskStatus";

// projects-r4x6: depth-first flatten of the descendant subtree so the drawer
// can render an indented hierarchy without recursive components. Cycle-safe
// via a visited set; orphans (parent not in `nodes`) are skipped.
function flattenSubtree(
  nodes: TaskDescendant[],
  rootId: string,
): { node: TaskDescendant; depth: number }[] {
  const byParent = new Map<string, TaskDescendant[]>();
  for (const n of nodes) {
    const key = n.parent_task_id ?? "";
    const bucket = byParent.get(key) ?? [];
    bucket.push(n);
    byParent.set(key, bucket);
  }
  const out: { node: TaskDescendant; depth: number }[] = [];
  const visited = new Set<string>();
  function walk(parentId: string, depth: number) {
    const kids = byParent.get(parentId) ?? [];
    for (const k of kids) {
      if (visited.has(k.id)) continue;
      visited.add(k.id);
      out.push({ node: k, depth });
      walk(k.id, depth + 1);
    }
  }
  walk(rootId, 0);
  return out;
}

type NotifyOutcome = NonNullable<
  Task["assignees"][number]["notification_outcome"]
>;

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

const APPROVAL_DECISION_LABEL: Record<TaskApproval["decision"], string> = {
  pending: "Kutmoqda",
  approved: "Tasdiqladi",
  rejected: "Rad etdi",
  stale: "Eskirdi",
};

const APPROVAL_DECISION_CLASS: Record<TaskApproval["decision"], string> = {
  pending: "bg-slate-100 text-slate-600 hover:bg-slate-100",
  approved: "bg-emerald-100 text-emerald-700 hover:bg-emerald-100",
  rejected: "bg-destructive/15 text-destructive hover:bg-destructive/15",
  stale: "bg-slate-50 text-slate-400 hover:bg-slate-50",
};

type Prompt =
  | { kind: "delayed"; next: TaskStatus | null }
  | { kind: "cancel" }
  | { kind: "reject" }
  | { kind: "removal" }
  | null;

const EMPTY_TASK_FILES: TaskFile[] = [];

function RosterEditor({ task, users, search, onSearch, pending, onSave }: {
  task: Task;
  users: User[];
  search: string;
  onSearch: (value: string) => void;
  pending: boolean;
  onSave: (assigneeIds: string[], supervisorIds: string[]) => void;
}) {
  const [assigneeIds, setAssigneeIds] = useState(task.assignees.map((item) => item.user_id));
  const [supervisorIds, setSupervisorIds] = useState((task.supervisors ?? []).map((item) => item.user_id));
  const needle = search.trim().toLocaleLowerCase();
  const matches = users.filter((user) => !needle || `${user.full_name} ${user.job_title ?? ""}`.toLocaleLowerCase().includes(needle));
  const toggle = (id: string, target: "assignee" | "supervisor") => {
    const setter = target === "assignee" ? setAssigneeIds : setSupervisorIds;
    const current = target === "assignee" ? assigneeIds : supervisorIds;
    setter(current.includes(id) ? current.filter((value) => value !== id) : [...current, id]);
  };
  return <div className="space-y-2"><Input value={search} onChange={(event: ChangeEvent<HTMLInputElement>) => onSearch(event.target.value)} placeholder="Ism yoki lavozim bo'yicha qidiring" /><div className="max-h-52 overflow-y-auto rounded border">{matches.map((user) => <div key={user.id} className="flex items-center gap-2 border-b px-2 py-2 text-xs last:border-0"><span className="min-w-0 flex-1 truncate">{user.full_name} · {user.job_title ?? user.role}</span><label className="flex items-center gap-1"><input type="checkbox" checked={assigneeIds.includes(user.id)} onChange={() => toggle(user.id, "assignee")} />Ijrochi</label><label className="flex items-center gap-1"><input type="checkbox" checked={supervisorIds.includes(user.id)} onChange={() => toggle(user.id, "supervisor")} />Nazoratchi</label></div>)}</div><Button type="button" size="sm" disabled={!assigneeIds.length || pending} onClick={() => onSave(assigneeIds, supervisorIds)}>{pending ? "Saqlanmoqda…" : "Tarkibni saqlash"}</Button></div>;
}

function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

function isImageFile(file: TaskFile): boolean {
  return (
    file.content_type?.startsWith("image/") === true ||
    /\.(avif|gif|jpe?g|png|svg|webp)$/i.test(file.filename)
  );
}

function isAudioFile(file: TaskFile): boolean {
  return (
    file.content_type?.startsWith("audio/") === true ||
    /\.(aac|m4a|mp3|oga|ogg|opus|wav|weba|webm)$/i.test(file.filename)
  );
}

export function TaskDrawer({
  taskId,
  onClose,
}: {
  taskId: string;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const me = useAuthStore((s) => s.user);
  const [prompt, setPrompt] = useState<Prompt>(null);
  const [reasonText, setReasonText] = useState("");
  const [mutationError, setMutationError] = useState<string | null>(null);
  const [tab, setTab] = useState<"details" | "comments" | "history">(
    "details",
  );
  // projects-rl1p: sub-task creation modal state.
  const [subTaskOpen, setSubTaskOpen] = useState(false);
  // samaradorlik-hpj: effort-estimate review wizard modal state.
  const [reviewOpen, setReviewOpen] = useState(false);
  const [rosterEditing, setRosterEditing] = useState(false);
  const [rosterSearch, setRosterSearch] = useState("");
  // projects-q7t9.2: in_progress executor response composer state. Files are
  // uploaded eagerly so server-side checks fail fast; submit groups them into
  // a TaskResponse via POST /tasks/{id}/responses.
  const [responseComment, setResponseComment] = useState("");
  const [responseFiles, setResponseFiles] = useState<
    { id: string; filename: string; size_bytes: number }[]
  >([]);
  const [responseUploading, setResponseUploading] = useState(false);
  const responseFileInput = useRef<HTMLInputElement | null>(null);
  // samaradorlik-3vu.5: per-field value state for form_fields on the task.
  // Key: field id (UUID), value: number or uploaded file id.
  const [fieldNumberValues, setFieldNumberValues] = useState<
    Record<string, string>
  >({});
  const [fieldFileValues, setFieldFileValues] = useState<
    Record<string, { id: string; filename: string; size_bytes: number }>
  >({});
  const [fieldFileUploading, setFieldFileUploading] = useState<
    Record<string, boolean>
  >({});
  const [fieldErrors, setFieldErrors] = useState<string | null>(null);
  const fieldFileInputRefs = useRef<Map<string, HTMLInputElement | null>>(new Map());
  const [fileUrls, setFileUrls] = useState<Record<string, string>>({});
  const [previewFile, setPreviewFile] = useState<TaskFile | null>(null);

  const { data: task, isLoading } = useQuery({
    queryKey: ["task", taskId],
    queryFn: () => tasksApi.get(taskId).then((r) => r.data as Task),
  });
  const { data: taskFiles = EMPTY_TASK_FILES } = useQuery({
    queryKey: ["task", taskId, "files"],
    queryFn: () => tasksApi.listFiles(taskId).then((r) => r.data as TaskFile[]),
    enabled: !!task,
  });

  // File endpoints require bearer auth, so native <img>/<audio> URLs cannot
  // be used. Stream each previewable file through the authenticated API and
  // release every Blob URL on replacement/unmount.
  useEffect(() => {
    let disposed = false;
    const urls: string[] = [];

    async function loadPreviewUrls() {
      const previewable = taskFiles.filter(
        (file) => isImageFile(file) || isAudioFile(file),
      );
      if (previewable.length === 0) {
        setFileUrls({});
        return;
      }
      const entries = await Promise.all(
        previewable.map(async (file) => {
          const response = await tasksApi.downloadFile(taskId, file.id);
          const url = URL.createObjectURL(response.data as Blob);
          if (disposed) {
            URL.revokeObjectURL(url);
            return null;
          }
          urls.push(url);
          return [file.id, url] as const;
        }),
      );
      if (disposed) return;
      setFileUrls(
        Object.fromEntries(
          entries.filter(
            (entry): entry is readonly [string, string] => entry !== null,
          ),
        ),
      );
    }

    loadPreviewUrls().catch(() => {
      if (!disposed) setFileUrls({});
    });
    return () => {
      disposed = true;
      urls.forEach((url) => URL.revokeObjectURL(url));
    };
  }, [taskFiles, taskId]);
  const { data: assignableUsers } = useQuery({
    queryKey: ["assignable-users"],
    queryFn: () => taskFlowApi.assignableUsers().then((response) => response.data as User[]),
    enabled: rosterEditing,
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

  // Approval chain — fetched only when status=in_review so we can render the
  // full approver list for context. Pending pointer is on the task itself.
  const { data: approvals } = useQuery({
    queryKey: ["task", taskId, "approvals"],
    queryFn: () =>
      tasksApi.listApprovals(taskId).then((r) => r.data as TaskApproval[]),
    enabled: !!task && task.status === "in_review",
  });

  // projects-rl1p: parent → ... → current breadcrumb. Skip the lookup for
  // root tasks since the chain would just be the current task itself.
  const { data: ancestors } = useQuery({
    queryKey: ["task", taskId, "ancestors"],
    queryFn: () =>
      tasksApi.ancestors(taskId).then((r) => r.data as TaskAncestor[]),
    enabled: !!task && !!task.parent_task_id,
  });

  // projects-r4x6: full descendant subtree (recursive). Flat task list is
  // scoped to direct creator/assignee involvement, so ancestors rely on this
  // tree to see sub-tasks delegated further down the chain.
  const { data: descendants } = useQuery({
    queryKey: ["task", taskId, "descendants"],
    queryFn: () =>
      tasksApi.descendants(taskId).then((r) => r.data as TaskDescendant[]),
    enabled: !!task,
  });

  // TASK_FLOW.md §11: when the canceller opens the cancel prompt, surface the
  // descendants that will auto-cancel so they confirm cascade scope before
  // submitting. Endpoint mirrors the backend BFS used at cancel time.
  const { data: cascadePreview, isLoading: cascadeLoading } = useQuery({
    queryKey: ["task", taskId, "cascade-preview"],
    queryFn: () =>
      tasksApi
        .cascadePreview(taskId)
        .then((r) => r.data as TaskCascadePreviewItem[]),
    enabled: prompt?.kind === "cancel",
    staleTime: 0,
  });

  // projects-q7t9.2: list of executor responses on the task. Visible to
  // anyone who can read the task; composer below is gated to executors when
  // status === IN_PROGRESS.
  const { data: responses } = useQuery({
    queryKey: ["task", taskId, "responses"],
    queryFn: () =>
      tasksApi.listResponses(taskId).then((r) => r.data as TaskResponse[]),
    enabled: !!task,
  });

  // projects-xehn: aggregated descendant responses for creator-chain review.
  // Fires only when the subtree has nodes; backend 403s non-chain callers
  // (we hide the section on any non-200 / empty result).
  const { data: descendantResponses } = useQuery({
    queryKey: ["task", taskId, "descendant-responses"],
    queryFn: () =>
      tasksApi
        .listDescendantResponses(taskId)
        .then((r) => r.data as DescendantTaskResponse[]),
    enabled: !!task && (descendants?.length ?? 0) > 0,
    retry: false,
  });
  const [expandedDescendantTasks, setExpandedDescendantTasks] = useState<
    Set<string>
  >(new Set());

  function invalidateAll() {
    qc.invalidateQueries({ queryKey: ["task", taskId] });
    qc.invalidateQueries({ queryKey: ["tasks"] });
    setPrompt(null);
    setReasonText("");
    setMutationError(null);
    setResponseComment("");
    setResponseFiles([]);
    setResponseUploading(false);
    setFieldNumberValues({});
    setFieldFileValues({});
    setFieldFileUploading({});
    setFieldErrors(null);
    qc.invalidateQueries({ queryKey: ["task", taskId, "responses"] });
  }

  function asDetail(err: unknown): string {
    return (
      (err as { response?: { data?: { detail?: string } } })?.response?.data
        ?.detail ?? "Xatolik"
    );
  }

  async function downloadAttachedFile(file: TaskFile) {
    try {
      const response = await tasksApi.downloadFile(taskId, file.id);
      const url = URL.createObjectURL(response.data as Blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = file.filename;
      link.rel = "noopener";
      document.body.appendChild(link);
      link.click();
      link.remove();
      // Let the browser start consuming the URL before releasing it.
      setTimeout(() => URL.revokeObjectURL(url), 1_000);
    } catch (err) {
      setMutationError(asDetail(err));
    }
  }

  async function openAttachedFile(file: TaskFile) {
    const cachedUrl = fileUrls[file.id];
    if (cachedUrl) {
      window.open(cachedUrl, "_blank", "noopener,noreferrer");
      return;
    }

    // Open synchronously from the click gesture; waiting for the authenticated
    // download first would make browsers treat the new tab as a blocked popup.
    const opened = window.open("about:blank", "_blank");
    if (!opened) {
      setMutationError("Brauzer yangi oynani blokladi. Popup ruxsatini yoqing.");
      return;
    }
    opened.opener = null;
    try {
      const url = URL.createObjectURL(
        (await tasksApi.downloadFile(taskId, file.id)).data as Blob,
      );
      opened.location.replace(url);
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (err) {
      opened.close();
      setMutationError(asDetail(err));
    }
  }

  const statusMutation = useMutation({
    mutationFn: (args: {
      next: TaskStatus;
      overdueReason?: string;
      proposedDeadline?: string;
    }) =>
      tasksApi.updateStatus(
        taskId,
        args.next,
        args.overdueReason
          ? {
              overdue_reason: args.overdueReason,
              proposed_deadline: args.proposedDeadline,
            }
          : undefined,
      ),
    onSuccess: invalidateAll,
    onError: (err) => setMutationError(asDetail(err)),
  });

  // TASK_FLOW.md §5: executor self-marks their own per-executor row COMPLETED
  // ("Men bajardim"). Does NOT move Task.status — the global → IN_REVIEW
  // transition stays gated on ALL executors being done.
  const assigneeCompleteMutation = useMutation({
    mutationFn: (userId: string) =>
      tasksApi.updateAssigneeStatus(taskId, userId, "completed"),
    onSuccess: invalidateAll,
    onError: (err) => setMutationError(asDetail(err)),
  });

  // projects-q7t9.2 + samaradorlik-3vu.5: executor response submission.
  const responseMutation = useMutation({
    mutationFn: (args: {
      comment?: string | null;
      attachment_ids: string[];
      field_values?: Array<{
        field_id: string;
        number_value?: number | null;
        file_id?: string | null;
      }> | null;
    }) => tasksApi.createResponse(taskId, args),
    onSuccess: invalidateAll,
    onError: (err) => setMutationError(asDetail(err)),
  });

  // samaradorlik-6fo.4: reviewer manual re-run of the Gemini relevance analysis.
  const reanalyzeMutation = useMutation({
    mutationFn: (responseId: string) =>
      tasksApi.reanalyzeResponse(taskId, responseId),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ["task", taskId, "responses"] }),
    onError: (err) => setMutationError(asDetail(err)),
  });

  const cancelMutation = useMutation({
    mutationFn: (reason: string) => tasksApi.cancel(taskId, reason),
    onSuccess: invalidateAll,
    onError: (err) => setMutationError(asDetail(err)),
  });

  const approveMutation = useMutation({
    mutationFn: (reason?: string) => tasksApi.approve(taskId, reason),
    onSuccess: invalidateAll,
    onError: (err) => setMutationError(asDetail(err)),
  });

  const rejectMutation = useMutation({
    mutationFn: (reason: string) => tasksApi.reject(taskId, reason),
    onSuccess: invalidateAll,
    onError: (err) => setMutationError(asDetail(err)),
  });

  const removalMutation = useMutation({
    mutationFn: (reason: string) =>
      tasksApi.createRemovalRequest(taskId, reason),
    onSuccess: invalidateAll,
    onError: (err) => setMutationError(asDetail(err)),
  });
  const rosterMutation = useMutation({
    mutationFn: async (data: { assigneeIds: string[]; supervisorIds: string[] }) => {
      await tasksApi.updateAssignees(taskId, { assignee_ids: data.assigneeIds });
      await tasksApi.updateSupervisors(taskId, data.supervisorIds);
    },
    onSuccess: () => { setRosterEditing(false); invalidateAll(); },
    onError: (err) => setMutationError(asDetail(err)),
  });

  function onTransitionClick(next: TaskStatus) {
    setMutationError(null);
    // TASK_FLOW.md §7: changing deadline while DELAYED flag active needs
    // an overdue_reason. We surface the same reason prompt before any
    // transition off in_progress when the flag is set, mirroring backend
    // validation in PATCH /tasks/{id}.
    const isDelayed = (task?.active_flags ?? []).includes("delayed");
    if (isDelayed && next !== task?.status) {
      setPrompt({ kind: "delayed", next });
      return;
    }
    statusMutation.mutate({ next });
  }

  async function submitPromptedReason() {
    const reason = reasonText.trim();
    if (reason.length < 3 || !prompt) return;
    if (prompt.kind === "cancel") {
      cancelMutation.mutate(reason);
    } else if (prompt.kind === "reject") {
      rejectMutation.mutate(reason);
    } else if (prompt.kind === "removal") {
      removalMutation.mutate(reason);
    } else if (prompt.kind === "delayed" && prompt.next) {
      // The PATCH stores the reason on the task so it shows in the detail
      // panel. The backend gate (TASK_FLOW.md §7) reads the STATUS body, not
      // the stored field, so the reason travels with the transition too —
      // together with a proposed deadline of "now", i.e. the moment the work
      // is actually being handed over. Without both, the transition 400s and
      // the executor can never close an overdue task.
      try {
        await tasksApi.update(taskId, { overdue_reason: reason });
        statusMutation.mutate({
          next: prompt.next,
          overdueReason: reason,
          proposedDeadline: new Date().toISOString(),
        });
      } catch (err) {
        setMutationError(asDetail(err));
      }
    }
  }

  // projects-q7t9.2: in_progress executor response composer. Files are
  // uploaded eagerly so server-side size/ownership checks fail fast; staged
  // rows can be removed before submitting the response.
  async function onResponseFilesPicked(files: FileList | null) {
    if (!files || files.length === 0 || !task) return;
    setMutationError(null);
    setResponseUploading(true);
    try {
      for (const f of Array.from(files)) {
        const res = await tasksApi.uploadFile(task.id, f);
        const row = res.data as {
          id: string;
          filename: string;
          size_bytes: number;
        };
        setResponseFiles((prev) => [
          ...prev,
          { id: row.id, filename: row.filename, size_bytes: row.size_bytes },
        ]);
      }
    } catch (err) {
      setMutationError(asDetail(err));
    } finally {
      setResponseUploading(false);
      if (responseFileInput.current) responseFileInput.current.value = "";
    }
  }

  async function removeStagedResponseFile(fileId: string) {
    if (!task) return;
    try {
      await tasksApi.deleteFile(task.id, fileId);
      setResponseFiles((prev) => prev.filter((f) => f.id !== fileId));
    } catch (err) {
      setMutationError(asDetail(err));
    }
  }

  // samaradorlik-3vu.5: upload a file for a specific FILE-type form field.
  // Uses the same task-file-upload endpoint as generic attachments; the
  // returned file id goes into field_values for that field.
  async function onFieldFilePicked(fieldId: string, file: File | null) {
    if (!file || !task) return;
    setMutationError(null);
    setFieldFileUploading((prev) => ({ ...prev, [fieldId]: true }));
    try {
      const res = await tasksApi.uploadFile(task.id, file);
      const row = res.data as { id: string; filename: string; size_bytes: number };
      setFieldFileValues((prev) => ({
        ...prev,
        [fieldId]: { id: row.id, filename: row.filename, size_bytes: row.size_bytes },
      }));
    } catch (err) {
      setMutationError(asDetail(err));
    } finally {
      setFieldFileUploading((prev) => ({ ...prev, [fieldId]: false }));
      const inp = fieldFileInputRefs.current.get(fieldId);
      if (inp) inp.value = "";
    }
  }

  async function downloadSampleFile(minioKey: string, filename: string) {
    try {
      const res = await tasksApi.downloadSampleFile(minioKey, filename);
      const blob = res.data as Blob;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.rel = "noopener";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch (err) {
      setMutationError(asDetail(err));
    }
  }

  function submitResponse() {
    const comment = responseComment.trim();
    const hasFormFields = (task?.form_fields?.length ?? 0) > 0;

    // samaradorlik-3vu.5: validate required form fields.
    if (hasFormFields) {
      for (const field of task!.form_fields!) {
        if (!field.required) continue;
        if (field.field_type === "number") {
          const val = fieldNumberValues[field.id];
          if (!val || val.trim() === "") {
            setFieldErrors(
              `"${field.label}" — raqam kiritilishi shart`,
            );
            return;
          }
        } else if (field.field_type === "file") {
          if (!fieldFileValues[field.id]) {
            setFieldErrors(`"${field.label}" — fayl yuklash shart`);
            return;
          }
        }
      }
    }

    setFieldErrors(null);

    // Any field file still uploading? Block submit.
    if (Object.values(fieldFileUploading).some(Boolean)) {
      setFieldErrors("Fayl yuklanishini kuting");
      return;
    }

    if (!comment && responseFiles.length === 0 && !hasFormFields) return;

    const fieldValues = hasFormFields
      ? task!.form_fields!.map((field) => {
          if (field.field_type === "number") {
            const raw = fieldNumberValues[field.id];
            return {
              field_id: field.id,
              number_value: raw !== undefined && raw !== "" ? parseFloat(raw) : null,
            };
          } else {
            return {
              field_id: field.id,
              file_id: fieldFileValues[field.id]?.id ?? null,
            };
          }
        })
      : null;

    responseMutation.mutate({
      comment: comment || null,
      attachment_ids: responseFiles.map((f) => f.id),
      field_values: fieldValues,
    });
  }

  const deadline = task?.deadline ? new Date(task.deadline) : null;
  const flags: TaskFlagType[] = task?.active_flags ?? [];
  const isDelayed = flags.includes("delayed");
  const isBlockedFlag = flags.includes("blocked");
  const isLocked = task?.status === "locked";
  const isTerminal =
    task?.status === "completed" ||
    task?.status === "cancelled" ||
    task?.status === "archived";

  const nextStatuses = task ? (STATUS_TRANSITIONS[task.status] ?? []) : [];
  // Strip "completed" from generic transition list — surfaced via dedicated
  // creator-only Approve CTA (TASK_FLOW.md §4 + §9). Same for in_review→
  // in_progress (Reject path).
  // Also strip in_progress→in_review from the generic list: it is surfaced via
  // the dedicated, executor-gated "Ko'rikka yuborish" CTA below (only shown
  // once ALL executors are COMPLETED — TASK_FLOW.md §5).
  const genericNextStatuses = nextStatuses.filter(
    (s) =>
      !(s === "completed") &&
      !(task?.status === "in_review" && s === "in_progress") &&
      !(task?.status === "in_progress" && s === "in_review"),
  );

  const isCreator = !!me && !!task && me.id === task.creator_id;
  const canEditRoster = isCreator || me?.role === "super_admin";
  const isAssignee =
    !!me && !!task && task.assignees.some((a) => a.user_id === me.id);
  // TASK_FLOW.md §5: the caller's own executor row + whether every executor is
  // done. Gates "Men bajardim" (self, not yet done) and "Ko'rikka yuborish"
  // (all done → any assignee may push to review).
  const myAssignee =
    !!me && !!task
      ? task.assignees.find((a) => a.user_id === me.id) ?? null
      : null;
  const allExecutorsDone =
    !!task &&
    task.assignees.length > 0 &&
    task.assignees.every((a) => a.status === "completed");
  const isPendingApprover =
    !!me && task?.pending_approval?.approver_id === me.id;
  // projects-2jnn.4: comment thread is participant-only (matches backend
  // _can_access_task_comments: super admin / creator / assignee).
  const showCommentsTab =
    !!task &&
    !!me &&
    (me.role === "super_admin" || isCreator || isAssignee);

  // TASK_FLOW.md §4: only the creator can complete IN_REVIEW → COMPLETED,
  // and only after the approval chain is fully approved.
  const canApproveNow = task?.status === "in_review" && isPendingApprover;
  // The final approver IS the creator path: when chain is fully approved the
  // backend auto-flips status; the creator-only check is enforced server-side.

  const cancelEligible = !!task && canCancelTask(me?.role, task.status);
  const removalEligible =
    !!task &&
    isAssignee &&
    !isCreator &&
    !isTerminal &&
    task.status !== "locked";

  const holIdx = indexHolidays(holidays ?? []);
  const cfgEffective = workCfg ?? DEFAULT_WORK_CONFIG;
  const isOverdueDate =
    !!deadline && deadline < new Date() && !isTerminal && !isLocked;
  const businessDaysLeft =
    deadline && !isOverdueDate && !isTerminal && !isLocked
      ? businessDaysUntil(deadline, cfgEffective, holIdx)
      : null;

  const promptTitle =
    prompt?.kind === "cancel"
      ? "Topshiriqni bekor qilish sababi"
      : prompt?.kind === "reject"
        ? "Rad etish sababi"
        : prompt?.kind === "removal"
          ? "Olib tashlash so'rovi sababi"
          : prompt?.kind === "delayed"
            ? "Kechikish sababi (majburiy)"
            : "";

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
                <Badge
                  variant="secondary"
                  className={STATUS_CLASS[task.status]}
                >
                  {isLocked && <MSIcon name="lock" className="h-3 w-3 mr-1" />}
                  {STATUS_LABEL[task.status]}
                </Badge>
                {flags.map((f) => (
                  <Badge
                    key={f}
                    variant="secondary"
                    className={cn("gap-1", FLAG_CLASS[f])}
                  >
                    {f === "escalated" && <MSIcon name="policy" className="h-3 w-3" />}
                    {FLAG_LABEL[f]}
                  </Badge>
                ))}
                <Badge
                  variant="secondary"
                  className={PRIORITY_CLASS[task.priority]}
                >
                  {PRIORITY_LABEL[task.priority]}
                </Badge>
                <Badge variant="outline">{TYPE_LABEL[task.type]}</Badge>
              </div>
              <SheetTitle className="text-lg leading-snug text-left">
                {task.title}
              </SheetTitle>
              {(showHistoryTab || showCommentsTab) && (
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
                  {showCommentsTab && (
                    <button
                      type="button"
                      onClick={() => setTab("comments")}
                      className={cn(
                        "px-3 py-1.5 text-sm font-medium border-b-2 -mb-px transition-colors",
                        tab === "comments"
                          ? "border-primary text-primary"
                          : "border-transparent text-muted-foreground hover:text-foreground",
                      )}
                    >
                      Izohlar
                    </button>
                  )}
                  {showHistoryTab && (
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
                  )}
                </div>
              )}
            </SheetHeader>

            {tab === "history" && showHistoryTab ? (
              <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-4 sm:py-5">
                <TaskHistoryPanel taskId={taskId} />
              </div>
            ) : tab === "comments" && showCommentsTab ? (
              <div className="flex-1 min-h-0 flex flex-col px-4 sm:px-6 py-4 sm:py-5">
                <CommentThread taskId={taskId} meId={me?.id ?? null} />
              </div>
            ) : (
              <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-4 sm:py-5 space-y-5">
                {isLocked && (
                  <section className="rounded-md border border-zinc-300 bg-zinc-50 px-3 py-2 text-xs">
                    <p className="font-semibold flex items-center gap-1 text-zinc-700">
                      <MSIcon name="lock" className="h-3.5 w-3.5" />
                      Bog'liq topshiriqlar tugamaguncha qulflangan
                    </p>
                    <p className="text-zinc-600 mt-1">
                      {task.depends_on_ids?.length ?? 0} ota topshiriq COMPLETED
                      holatga o'tgach, avtomatik ASSIGNED bo'ladi (TASK_FLOW
                      §11).
                    </p>
                  </section>
                )}

                {task.description && (
                  <section>
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                      <MSIcon name="description" className="h-3.5 w-3.5" />
                      Tavsif
                    </h3>
                    <p className="text-sm whitespace-pre-wrap">
                      {task.description}
                    </p>
                  </section>
                )}

                {taskFiles.length > 0 && (
                  <section className="space-y-2">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                      <MSIcon name="attach_file" className="h-3.5 w-3.5" />
                      Biriktirilgan fayllar ({taskFiles.length})
                    </h3>
                    {taskFiles.some(isImageFile) && (
                      <div className="flex flex-wrap gap-2">
                        {taskFiles.filter(isImageFile).map((file) => (
                          <button
                            key={file.id}
                            type="button"
                            className="h-20 w-20 overflow-hidden rounded-md border bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            title={`${file.filename} — katta ko'rish`}
                            onClick={() => setPreviewFile(file)}
                          >
                            {fileUrls[file.id] ? (
                              <img
                                src={fileUrls[file.id]}
                                alt={file.filename}
                                className="h-full w-full object-cover"
                              />
                            ) : (
                              <span className="flex h-full items-center justify-center text-muted-foreground">
                                <MSIcon name="image" className="h-5 w-5" />
                              </span>
                            )}
                          </button>
                        ))}
                      </div>
                    )}
                    <ul className="space-y-1">
                      {taskFiles.map((file) => (
                        <li
                          key={file.id}
                          className="rounded-md border px-2.5 py-2 text-xs"
                        >
                          <div className="flex min-w-0 items-center gap-2">
                            <MSIcon
                              name={isAudioFile(file) ? "music_note" : isImageFile(file) ? "image" : "attach_file"}
                              className="h-4 w-4 shrink-0 text-muted-foreground"
                            />
                            <span className="min-w-0 flex-1 truncate" title={file.filename}>
                              {file.filename}
                            </span>
                            <span className="shrink-0 text-muted-foreground">
                              {formatBytes(file.size_bytes)}
                            </span>
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              className="h-7 px-2 text-xs"
                              onClick={() => openAttachedFile(file)}
                            >
                              Ochish
                            </Button>
                            <Button
                              type="button"
                              variant="ghost"
                              size="sm"
                              className="h-7 px-2 text-xs"
                              onClick={() => downloadAttachedFile(file)}
                            >
                              Yuklash
                            </Button>
                          </div>
                          {isAudioFile(file) && fileUrls[file.id] && (
                            <audio controls preload="metadata" className="mt-2 h-8 w-full">
                              <source src={fileUrls[file.id]} type={file.content_type ?? undefined} />
                              Brauzeringiz audio tinglashni qo'llab-quvvatlamaydi.
                            </audio>
                          )}
                        </li>
                      ))}
                    </ul>
                  </section>
                )}

                <section className="grid grid-cols-2 gap-3">
                  <div>
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                      <MSIcon name="schedule" className="h-3.5 w-3.5" />
                      Deadline
                    </h3>
                    {deadline ? (
                      <p
                        className={cn(
                          "text-sm font-mono",
                          isDelayed || isOverdueDate
                            ? "text-destructive font-bold"
                            : "",
                        )}
                      >
                        {formatUzDate(deadline, { year: true, time: true })}
                        {(isDelayed || isOverdueDate) && (
                          <span className="ml-1">⚠</span>
                        )}
                      </p>
                    ) : (
                      <p className="text-sm text-muted-foreground">—</p>
                    )}
                    {isBlockedFlag && (
                      <p className="text-[11px] text-destructive mt-0.5">
                        Bloker faol — deadline pauza qilingan
                      </p>
                    )}
                    {businessDaysLeft !== null && (
                      <p className="text-[11px] text-muted-foreground mt-0.5">
                        {businessDaysLeft} ish kuni qoldi
                      </p>
                    )}
                  </div>
                  <div>
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                      <MSIcon name="block" className="h-3.5 w-3.5" />
                      Blokerlar
                    </h3>
                    <p className="text-sm">
                      {task.active_blocker_count > 0 ? (
                        <span className="text-destructive font-semibold flex items-center gap-1">
                          <MSIcon name="report" className="h-4 w-4" />{" "}
                          {task.active_blocker_count} faol
                        </span>
                      ) : (
                        <span className="text-muted-foreground">—</span>
                      )}
                    </p>
                  </div>
                  {task.source_name && (
                    <div>
                      <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                        <MSIcon name="source" className="h-3.5 w-3.5" />
                        Manba
                      </h3>
                      <p className="text-sm break-words">{task.source_name}</p>
                    </div>
                  )}
                  {/* Topshiriqni kim bergani. `creator_id` bor edi, lekin
                      ekranda ism yo'q edi — «bu topshiriqni kim yubordi?»
                      degan savolga javob beradigan joy qolmagandi. */}
                  <div>
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                      <MSIcon name="person" className="h-3.5 w-3.5" />
                      Yaratuvchi
                    </h3>
                    <p className="text-sm break-words">
                      {task.creator_name ?? "—"}
                    </p>
                    {(task.creator_job_title ||
                      task.creator_department_name) && (
                      <p className="text-xs text-muted-foreground break-words">
                        {[task.creator_job_title, task.creator_department_name]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                    )}
                  </div>
                </section>

                <section className="space-y-3 rounded-lg border p-3">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Ijrochilar va nazoratchilar</h3>
                    {canEditRoster && <Button type="button" size="sm" variant="outline" onClick={() => setRosterEditing((value) => !value)}><MSIcon name="edit" className="mr-1 h-3.5 w-3.5" />Tahrirlash</Button>}
                  </div>
                  {!rosterEditing ? <>
                    <p className="text-sm"><span className="text-muted-foreground">Ijrochi: </span>{task.assignees.map((person) => person.full_name).join(", ") || "—"}</p>
                    {(task.supervisors?.length ?? 0) > 0 && <p className="text-sm"><span className="text-muted-foreground">Nazoratchi: </span>{task.supervisors!.map((person) => person.full_name).join(", ")}</p>}
                  </> : <RosterEditor task={task} users={assignableUsers ?? []} search={rosterSearch} onSearch={setRosterSearch} pending={rosterMutation.isPending} onSave={(assigneeIds, supervisorIds) => rosterMutation.mutate({ assigneeIds, supervisorIds })} />}
                </section>

                {task.overdue_reason && (
                  <section>
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                      <MSIcon name="running_with_errors" className="h-3.5 w-3.5" />
                      Kechikish sababi
                    </h3>
                    <p className="text-sm bg-destructive/10 border border-destructive/20 rounded px-3 py-2">
                      {task.overdue_reason}
                    </p>
                  </section>
                )}

                {task.cancellation_reason && task.status === "cancelled" && (
                  <section>
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                      <MSIcon name="cancel" className="h-3.5 w-3.5" />
                      Bekor qilish sababi
                    </h3>
                    <p className="text-sm bg-rose-50 border border-rose-200 rounded px-3 py-2">
                      {task.cancellation_reason}
                    </p>
                  </section>
                )}

                {ancestors && ancestors.length > 1 && (
                  <section>
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                      <MSIcon name="account_tree" className="h-3.5 w-3.5" />
                      Ota topshiriq zanjiri
                    </h3>
                    <ol className="flex flex-wrap items-center gap-1.5 text-xs">
                      {ancestors.slice(0, -1).map((anc, idx) => (
                        <li key={anc.id} className="flex items-center gap-1.5">
                          <Badge
                            variant="outline"
                            className="font-normal max-w-[160px] truncate"
                            title={anc.title}
                          >
                            {anc.title}
                          </Badge>
                          <Badge
                            variant="secondary"
                            className={STATUS_CLASS[anc.status]}
                          >
                            {STATUS_LABEL[anc.status]}
                          </Badge>
                          {idx < ancestors.length - 2 && (
                            <MSIcon name="arrow_forward" className="h-3 w-3 text-muted-foreground" />
                          )}
                        </li>
                      ))}
                    </ol>
                  </section>
                )}

                {task.last_rejection && (
                  <section>
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-destructive uppercase tracking-wide mb-1.5">
                      <MSIcon name="thumb_down" className="h-3.5 w-3.5" />
                      Rad etildi
                    </h3>
                    {/* projects-l350: persistent rejection banner. Surfaces
                        the latest REJECTED approval reason so creator + every
                        assignee in the delegation chain (B/C/D under the
                        ancestor that pushed the work down) can see why the
                        task was sent back, even after status drops to
                        in_progress for the resubmit cycle. */}
                    <div className="border border-destructive/40 bg-destructive/5 rounded px-3 py-2 text-xs space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <Badge variant="outline" className="font-mono">
                          R{task.last_rejection.round}
                        </Badge>
                        <span className="font-medium">
                          {task.assignees.find(
                            (a) =>
                              a.user_id === task.last_rejection!.approver_id,
                          )?.full_name ??
                            task.last_rejection.approver_id.slice(0, 8)}
                        </span>
                        {task.last_rejection.decided_at && (
                          <span className="text-muted-foreground">
                            {new Date(
                              task.last_rejection.decided_at,
                            ).toLocaleString("uz-UZ")}
                          </span>
                        )}
                      </div>
                      {task.last_rejection.reason && (
                        <p className="text-foreground whitespace-pre-wrap">
                          {task.last_rejection.reason}
                        </p>
                      )}
                    </div>
                  </section>
                )}

                {approvals && approvals.length > 0 && (
                  <section>
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                      <MSIcon name="how_to_reg" className="h-3.5 w-3.5" />
                      Tasdiqlovchi
                    </h3>
                    {/* projects-rl1p: chain is creator-only — show the latest
                        round's L0 row (the active decision) instead of the
                        old multi-level breakdown. */}
                    {(() => {
                      const latestRound = Math.max(
                        ...approvals.map((a) => a.round),
                      );
                      const row =
                        approvals.find(
                          (a) => a.round === latestRound && a.level === 0,
                        ) ?? approvals[0];
                      const creator = task.assignees.find(
                        (a) => a.user_id === row.approver_id,
                      );
                      return (
                        <div className="flex items-center gap-2 text-xs border rounded px-2 py-1.5">
                          <Badge variant="outline" className="font-mono">
                            R{row.round}
                          </Badge>
                          <span className="font-medium truncate">
                            {row.approver_name ??
                              creator?.full_name ??
                              row.approver_id.slice(0, 8)}
                          </span>
                          <Badge
                            variant="secondary"
                            className={APPROVAL_DECISION_CLASS[row.decision]}
                          >
                            {APPROVAL_DECISION_LABEL[row.decision]}
                          </Badge>
                          {row.reason && (
                            <span className="text-muted-foreground truncate">
                              {row.reason}
                            </span>
                          )}
                        </div>
                      );
                    })()}
                  </section>
                )}

                {(isAssignee || isCreator) && !isTerminal && (
                  <section>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      className="gap-1.5"
                      onClick={() => setSubTaskOpen(true)}
                    >
                      Sub-topshiriq yaratish
                      <MSIcon name="add" className="h-4 w-4" />
                    </Button>
                  </section>
                )}

                {descendants && descendants.length > 0 && (
                  <section>
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1.5">
                      <MSIcon name="account_tree" className="h-3.5 w-3.5" />
                      Sub-topshiriqlar ({descendants.length})
                    </h3>
                    <ul className="space-y-1">
                      {flattenSubtree(descendants, taskId).map(
                        ({ node, depth }) => (
                          <li
                            key={node.id}
                            className="flex items-center gap-2 text-xs border rounded px-2 py-1.5"
                            style={{ paddingLeft: 8 + depth * 16 }}
                          >
                            <span
                              className="flex-1 truncate"
                              title={node.title}
                            >
                              {depth > 0 && (
                                <span className="text-muted-foreground mr-1">
                                  └
                                </span>
                              )}
                              {node.title}
                            </span>
                            <Badge
                              variant="secondary"
                              className={STATUS_CLASS[node.status]}
                            >
                              {STATUS_LABEL[node.status]}
                            </Badge>
                          </li>
                        ),
                      )}
                    </ul>
                  </section>
                )}

                <section>
                  <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-2">
                    <MSIcon name="group" className="h-3.5 w-3.5" />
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
                          {/* Lavozim + bo'lim pochtadan ustun: bir xil ismli
                              ikki xodimni ajratadigan narsa shu. */}
                          {(a.job_title || a.department_name) && (
                            <p className="text-xs text-muted-foreground truncate">
                              {[a.job_title, a.department_name]
                                .filter(Boolean)
                                .join(" · ")}
                            </p>
                          )}
                          <p className="text-xs text-muted-foreground truncate">
                            {a.email}
                          </p>
                          <p className="text-[10px] text-muted-foreground truncate mt-0.5">
                            Bildirishnoma:{" "}
                            {NOTIFY_LABEL[a.notification_outcome ?? "pending"]}
                            {a.notification_skip_reason
                              ? ` (${a.notification_skip_reason})`
                              : ""}
                          </p>
                          {/* samaradorlik-hpj: per-executor effort estimate.
                              Absent until that executor completes the wizard. */}
                          <p className="text-[10px] text-muted-foreground truncate mt-0.5">
                            Baholash:{" "}
                            {a.reviewed_at
                              ? a.effort_estimate ?? "—"
                              : "kutilmoqda"}
                          </p>
                        </div>
                        {a.is_responsible && (
                          <Badge
                            variant="secondary"
                            className="bg-primary/15 text-primary hover:bg-primary/15"
                          >
                            Mas'ul
                          </Badge>
                        )}
                        <Badge
                          variant="secondary"
                          className={
                            NOTIFY_CLASS[a.notification_outcome ?? "pending"]
                          }
                        >
                          {NOTIFY_LABEL[a.notification_outcome ?? "pending"]}
                        </Badge>
                        <Badge
                          variant="secondary"
                          className={STATUS_CLASS[a.status]}
                        >
                          {STATUS_LABEL[a.status]}
                        </Badge>
                      </div>
                    ))}
                  </div>
                </section>

                <Separator />
                {/* projects-q7t9.2: in_progress executor response composer +
                    chronological list of submitted responses. Replaces the
                    prior pattern of stuffing comment + files into IN_REVIEW. */}
                {(responses?.length ?? 0) > 0 && (
                  <section className="space-y-2">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                      <MSIcon name="forum" className="h-3.5 w-3.5" />
                      Ijro javoblari
                    </h3>
                    <ul className="space-y-2">
                      {responses!.map((r) => (
                        <li
                          key={r.id}
                          className="rounded-md border bg-muted/30 px-3 py-2 text-xs space-y-1.5"
                        >
                          <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                            <span className="font-medium text-foreground truncate">
                              {r.author.full_name}
                            </span>
                            <span>
                              {new Date(r.created_at).toLocaleString("uz-UZ", {
                                dateStyle: "short",
                                timeStyle: "short",
                              })}
                            </span>
                          </div>
                          {r.comment && (
                            <p className="whitespace-pre-wrap break-words">
                              {r.comment}
                            </p>
                          )}
                          {/* samaradorlik-6fo: relevance score badge + reasoning */}
                          <RelevanceBadge
                            response={r}
                            canReanalyze={isCreator}
                            reanalyzing={
                              reanalyzeMutation.isPending &&
                              reanalyzeMutation.variables === r.id
                            }
                            onReanalyze={() => reanalyzeMutation.mutate(r.id)}
                          />
                          {r.files.length > 0 && (
                            <ul className="space-y-1">
                              {r.files.map((f) => (
                                <li
                                  key={f.id}
                                  className="flex items-center gap-2 text-[11px]"
                                >
                                  <MSIcon name="attach_file" className="h-3 w-3 text-muted-foreground shrink-0" />
                                  <button
                                    type="button"
                                    className="flex-1 truncate text-left text-primary hover:underline"
                                    title={f.filename}
                                    onClick={async () => {
                                      try {
                                        const res = await tasksApi.downloadFile(
                                          taskId,
                                          f.id,
                                        );
                                        const blob = res.data as Blob;
                                        const url = URL.createObjectURL(blob);
                                        const a = document.createElement("a");
                                        a.href = url;
                                        a.download = f.filename;
                                        a.rel = "noopener";
                                        document.body.appendChild(a);
                                        a.click();
                                        a.remove();
                                        setTimeout(() => URL.revokeObjectURL(url), 0);
                                      } catch (err) {
                                        setMutationError(asDetail(err));
                                      }
                                    }}
                                  >
                                    {f.filename}
                                  </button>
                                  <span className="text-muted-foreground shrink-0">
                                    {formatBytes(f.size_bytes)}
                                  </span>
                                </li>
                              ))}
                            </ul>
                          )}
                          {r.author.id === me?.id && (
                            <div className="pt-1">
                              <TaskResponseProblemSection taskId={task.id} responseId={r.id} />
                            </div>
                          )}
                        </li>
                      ))}
                    </ul>
                  </section>
                )}

                {/* projects-xehn: aggregated TaskResponses from descendant
                    sub-tasks, grouped per sub-task. Backend gates to caller's
                    creator-chain; section is hidden when result is empty/403. */}
                {(descendantResponses?.length ?? 0) > 0 && (
                  <section className="space-y-2">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                      <MSIcon name="forum" className="h-3.5 w-3.5" />
                      Sub-topshiriq javoblari
                    </h3>
                    <ul className="space-y-2">
                      {Array.from(
                        descendantResponses!
                          .reduce((acc, r) => {
                            const k = r.sub_task.id;
                            const bucket = acc.get(k) ?? {
                              sub_task: r.sub_task,
                              items: [] as DescendantTaskResponse[],
                            };
                            bucket.items.push(r);
                            acc.set(k, bucket);
                            return acc;
                          }, new Map<string, { sub_task: DescendantTaskResponse["sub_task"]; items: DescendantTaskResponse[] }>())
                          .values(),
                      )
                        .sort((a, b) => {
                          if (a.sub_task.depth !== b.sub_task.depth)
                            return a.sub_task.depth - b.sub_task.depth;
                          return a.sub_task.title.localeCompare(b.sub_task.title);
                        })
                        .map(({ sub_task, items }) => {
                          const open = expandedDescendantTasks.has(sub_task.id);
                          return (
                            <li
                              key={sub_task.id}
                              className="rounded-md border bg-muted/30"
                            >
                              <button
                                type="button"
                                className="flex w-full items-center justify-between px-3 py-2 text-left text-xs"
                                onClick={() =>
                                  setExpandedDescendantTasks((prev) => {
                                    const next = new Set(prev);
                                    if (next.has(sub_task.id))
                                      next.delete(sub_task.id);
                                    else next.add(sub_task.id);
                                    return next;
                                  })
                                }
                              >
                                <span className="flex items-center gap-2 truncate">
                                  <span
                                    className="text-muted-foreground tabular-nums"
                                    aria-hidden
                                  >
                                    {open ? "▾" : "▸"}
                                  </span>
                                  <span className="truncate font-medium">
                                    {sub_task.title}
                                  </span>
                                  <span className="text-[10px] text-muted-foreground shrink-0">
                                    L{sub_task.depth}
                                  </span>
                                </span>
                                <span className="text-[11px] text-muted-foreground shrink-0">
                                  {items.length}
                                </span>
                              </button>
                              {open && (
                                <ul className="space-y-2 border-t px-3 py-2">
                                  {items
                                    .slice()
                                    .sort((a, b) =>
                                      a.created_at.localeCompare(b.created_at),
                                    )
                                    .map((r) => (
                                      <li
                                        key={r.id}
                                        className="rounded-md bg-background/60 px-2 py-1.5 text-xs space-y-1.5"
                                      >
                                        <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                                          <span className="font-medium text-foreground truncate">
                                            {r.author.full_name}
                                          </span>
                                          <span>
                                            {new Date(r.created_at).toLocaleString(
                                              "uz-UZ",
                                              {
                                                dateStyle: "short",
                                                timeStyle: "short",
                                              },
                                            )}
                                          </span>
                                        </div>
                                        {r.comment && (
                                          <p className="whitespace-pre-wrap break-words">
                                            {r.comment}
                                          </p>
                                        )}
                                        {r.files.length > 0 && (
                                          <ul className="space-y-1">
                                            {r.files.map((f) => (
                                              <li
                                                key={f.id}
                                                className="flex items-center gap-2 text-[11px]"
                                              >
                                                <MSIcon name="attach_file" className="h-3 w-3 text-muted-foreground shrink-0" />
                                                <button
                                                  type="button"
                                                  className="flex-1 truncate text-left text-primary hover:underline"
                                                  title={f.filename}
                                                  onClick={async () => {
                                                    try {
                                                      const res =
                                                        await tasksApi.downloadFile(
                                                          f.task_id,
                                                          f.id,
                                                        );
                                                      const blob = res.data as Blob;
                                                      const url =
                                                        URL.createObjectURL(blob);
                                                      const a =
                                                        document.createElement("a");
                                                      a.href = url;
                                                      a.download = f.filename;
                                                      a.rel = "noopener";
                                                      document.body.appendChild(a);
                                                      a.click();
                                                      a.remove();
                                                      setTimeout(
                                                        () =>
                                                          URL.revokeObjectURL(url),
                                                        0,
                                                      );
                                                    } catch (err) {
                                                      setMutationError(
                                                        asDetail(err),
                                                      );
                                                    }
                                                  }}
                                                >
                                                  {f.filename}
                                                </button>
                                                <span className="text-muted-foreground shrink-0">
                                                  {formatBytes(f.size_bytes)}
                                                </span>
                                              </li>
                                            ))}
                                          </ul>
                                        )}
                                      </li>
                                    ))}
                                </ul>
                              )}
                            </li>
                          );
                        })}
                    </ul>
                  </section>
                )}

                {(isCreator || me?.role === "super_admin") && (
                  <TaskResponseProblemSection taskId={task.id} />
                )}

                {task.status === "in_progress" && isAssignee && (
                  <section className="space-y-2">
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                      <MSIcon name="add_comment" className="h-3.5 w-3.5" />
                      Javob qo'shish
                    </h3>

                    {/* samaradorlik-3vu.5: render shablon forma fields when present */}
                    {(task.form_fields?.length ?? 0) > 0 && (
                      <div className="space-y-3 rounded-md border bg-muted/30 p-3">
                        <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
                          Shablon forma
                        </p>
                        {task.form_fields!.map((field) => (
                          <div key={field.id} className="space-y-1.5">
                            <Label className="text-xs">
                              {field.label}
                              {field.required && (
                                <span className="text-destructive ml-0.5">*</span>
                              )}
                            </Label>

                            {field.field_type === "number" ? (
                              <input
                                type="number"
                                step="any"
                                value={fieldNumberValues[field.id] ?? ""}
                                onChange={(e) =>
                                  setFieldNumberValues((prev) => ({
                                    ...prev,
                                    [field.id]: e.target.value,
                                  }))
                                }
                                placeholder="Raqam kiriting"
                                className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-sm transition-colors placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                              />
                            ) : (
                              <div className="space-y-1.5">
                                {field.instructions && (
                                  <p className="text-[11px] text-muted-foreground whitespace-pre-wrap">
                                    {field.instructions}
                                  </p>
                                )}
                                {field.sample_file_minio_key && (
                                  <button
                                    type="button"
                                    className="flex items-center gap-1.5 text-xs text-primary hover:underline"
                                    onClick={() =>
                                      downloadSampleFile(
                                        field.sample_file_minio_key!,
                                        field.sample_file_name ?? "namuna",
                                      )
                                    }
                                  >
                                    <MSIcon name="download" className="h-3.5 w-3.5" />
                                    {field.sample_file_name ?? "Namuna yuklab olish"}
                                  </button>
                                )}
                                {fieldFileValues[field.id] ? (
                                  <div className="flex items-center gap-2 text-xs border rounded px-2 py-1.5">
                                    <MSIcon name="attach_file" className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
                                    <span className="flex-1 truncate">
                                      {fieldFileValues[field.id].filename}
                                    </span>
                                    <span className="text-muted-foreground shrink-0">
                                      {formatBytes(fieldFileValues[field.id].size_bytes)}
                                    </span>
                                    <button
                                      type="button"
                                      className="text-muted-foreground hover:text-destructive shrink-0"
                                      onClick={() =>
                                        setFieldFileValues((prev) => {
                                          const next = { ...prev };
                                          delete next[field.id];
                                          return next;
                                        })
                                      }
                                      aria-label="O'chirish"
                                    >
                                      <MSIcon name="close" className="h-3 w-3" />
                                    </button>
                                  </div>
                                ) : (
                                  <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    className="gap-1 text-xs"
                                    loading={fieldFileUploading[field.id]}
                                    onClick={() =>
                                      fieldFileInputRefs.current.get(field.id)?.click()
                                    }
                                  >
                                    <MSIcon name="attach_file" className="h-3.5 w-3.5" />
                                    {fieldFileUploading[field.id]
                                      ? "Yuklanmoqda…"
                                      : "Fayl biriktirish"}
                                  </Button>
                                )}
                                <input
                                  type="file"
                                  className="hidden"
                                  ref={(el) => {
                                    fieldFileInputRefs.current.set(field.id, el);
                                  }}
                                  onChange={(e) =>
                                    onFieldFilePicked(
                                      field.id,
                                      e.currentTarget.files?.[0] ?? null,
                                    )
                                  }
                                />
                              </div>
                            )}
                          </div>
                        ))}
                        {fieldErrors && (
                          <p className="text-xs text-destructive bg-destructive/10 border border-destructive/30 rounded px-3 py-2">
                            {fieldErrors}
                          </p>
                        )}
                      </div>
                    )}

                    <Textarea
                      value={responseComment}
                      onChange={(e) => setResponseComment(e.target.value)}
                      rows={3}
                      placeholder="Bajarilgan ish bo'yicha izoh (ixtiyoriy)..."
                    />
                    <TaskResponseProblemSection taskId={task.id} />
                    <div className="flex items-center gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        className="gap-1"
                        loading={responseUploading}
                        onClick={() => responseFileInput.current?.click()}
                      >
                        <MSIcon name="attach_file" className="h-3.5 w-3.5" />
                        Fayl qo'shish
                      </Button>
                      {responseUploading && (
                        <span className="text-xs text-muted-foreground">
                          Yuklanmoqda…
                        </span>
                      )}
                      <input
                        ref={responseFileInput}
                        type="file"
                        multiple
                        className="hidden"
                        onChange={(e) =>
                          onResponseFilesPicked(e.currentTarget.files)
                        }
                      />
                    </div>
                    {responseFiles.length > 0 && (
                      <ul className="space-y-1">
                        {responseFiles.map((f) => (
                          <li
                            key={f.id}
                            className="flex items-center gap-2 text-xs border rounded px-2 py-1.5"
                          >
                            <MSIcon name="attach_file" className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
                            <span
                              className="flex-1 truncate"
                              title={f.filename}
                            >
                              {f.filename}
                            </span>
                            <span className="text-muted-foreground shrink-0">
                              {formatBytes(f.size_bytes)}
                            </span>
                            <button
                              type="button"
                              className="text-muted-foreground hover:text-destructive shrink-0"
                              onClick={() => removeStagedResponseFile(f.id)}
                              aria-label="O'chirish"
                            >
                              <MSIcon name="delete" className="h-3.5 w-3.5" />
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                    <Button
                      variant="default"
                      className="w-full"
                      loading={
                        responseUploading ||
                        responseMutation.isPending ||
                        Object.values(fieldFileUploading).some(Boolean)
                      }
                      disabled={
                        !responseComment.trim() &&
                        responseFiles.length === 0 &&
                        (task.form_fields?.length ?? 0) === 0
                      }
                      onClick={submitResponse}
                    >
                      Yuborish
                    </Button>
                  </section>
                )}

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
                  {task.cancelled_at && (
                    <p>
                      Bekor qilindi:{" "}
                      {new Date(task.cancelled_at).toLocaleString("uz-UZ", {
                        dateStyle: "short",
                        timeStyle: "short",
                      })}
                    </p>
                  )}
                </section>
              </div>
            )}

            {tab === "details" && !isTerminal && (
              <SheetFooter className="px-4 sm:px-6 py-4 border-t flex-col items-stretch gap-2 sm:flex-col sm:space-x-0">
                {prompt ? (
                  <div className="space-y-2">
                    {prompt.kind === "cancel" && (
                      <div className="rounded-md border border-rose-200 bg-rose-50/60 p-2 text-xs text-rose-800">
                        {cascadeLoading ? (
                          <span className="text-rose-700/70">
                            Bog'liq topshiriqlar tekshirilmoqda…
                          </span>
                        ) : (cascadePreview?.length ?? 0) > 0 ? (
                          <>
                            <p className="font-semibold mb-1">
                              {cascadePreview!.length} ta bog'liq topshiriq
                              avtomatik bekor qilinadi (TASK_FLOW §11):
                            </p>
                            <ul className="list-disc pl-4 space-y-0.5 max-h-32 overflow-auto">
                              {cascadePreview!.map((c) => (
                                <li key={c.id}>
                                  <span className="font-medium">{c.title}</span>{" "}
                                  <Badge
                                    variant="secondary"
                                    className={cn(
                                      "ml-1 align-middle text-[10px]",
                                      STATUS_CLASS[c.status],
                                    )}
                                  >
                                    {STATUS_LABEL[c.status]}
                                  </Badge>
                                </li>
                              ))}
                            </ul>
                          </>
                        ) : (
                          <span>Bog'liq topshiriq yo'q.</span>
                        )}
                      </div>
                    )}
                    <Label htmlFor="prompt-reason" className="text-xs">
                      {promptTitle}
                    </Label>
                    <Textarea
                      id="prompt-reason"
                      value={reasonText}
                      onChange={(e) => setReasonText(e.target.value)}
                      rows={2}
                      placeholder="Kamida 3 ta belgi..."
                    />
                    <div className="flex gap-2">
                      <Button
                        variant="ghost"
                        className="flex-1"
                        onClick={() => {
                          setPrompt(null);
                          setReasonText("");
                          setMutationError(null);
                        }}
                      >
                        Bekor
                      </Button>
                      <Button
                        variant={
                          prompt.kind === "cancel" || prompt.kind === "reject"
                            ? "destructive"
                            : "default"
                        }
                        className="flex-1"
                        loading={
                          cancelMutation.isPending ||
                          rejectMutation.isPending ||
                          removalMutation.isPending ||
                          statusMutation.isPending
                        }
                        disabled={reasonText.trim().length < 3}
                        onClick={submitPromptedReason}
                      >
                        Tasdiqlash
                      </Button>
                    </div>
                  </div>
                ) : (
                  <>
                    <h3 className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                      <MSIcon name="bolt" className="h-3.5 w-3.5" />
                      Amallar
                    </h3>
                    {genericNextStatuses.length > 0 && (
                      <div className="flex gap-2 flex-wrap">
                        {genericNextStatuses.map((s) => (
                          <Button
                            key={s}
                            variant="outline"
                            loading={statusMutation.isPending}
                            onClick={() => onTransitionClick(s)}
                            className={cn(
                              "gap-1 min-h-11 flex-1 sm:flex-none",
                              STATUS_CLASS[s],
                            )}
                          >
                            <MSIcon name="arrow_forward" className="h-3 w-3" />
                            {STATUS_LABEL[s]}
                          </Button>
                        ))}
                      </div>
                    )}

                    {/* samaradorlik-hpj: the review wizard is the executor's
                        first action after assignment — size the work, confirm
                        the priority, accept or contest the deadline. Shown
                        until reviewed_at is set; the watchdog re-nags in the
                        meantime. */}
                    {isAssignee && myAssignee && !myAssignee.reviewed_at && (
                      <Button
                        variant="default"
                        className="gap-1 min-h-11 bg-amber-600 hover:bg-amber-700"
                        onClick={() => setReviewOpen(true)}
                      >
                        <MSIcon name="speed" className="h-4 w-4" />
                        Topshiriqni baholash
                      </Button>
                    )}

                    {/* TASK_FLOW.md §5: send-to-review is gated on every
                        executor being COMPLETED. Until then, an executor who
                        is done marks only their own row via "Men bajardim".
                        Once all are done, any assignee may push to review. */}
                    {task.status === "in_progress" && isAssignee && (
                      <div className="flex flex-col gap-2">
                        {myAssignee && myAssignee.status !== "completed" && (
                          <Button
                            variant="outline"
                            className="gap-1 min-h-11"
                            loading={assigneeCompleteMutation.isPending}
                            onClick={() =>
                              assigneeCompleteMutation.mutate(myAssignee.user_id)
                            }
                          >
                            <MSIcon name="check" className="h-4 w-4" />
                            Men bajardim
                          </Button>
                        )}
                        {allExecutorsDone ? (
                          <Button
                            variant="default"
                            className="gap-1 min-h-11 bg-indigo-600 hover:bg-indigo-700"
                            loading={statusMutation.isPending}
                            onClick={() => onTransitionClick("in_review")}
                          >
                            <MSIcon name="rate_review" className="h-4 w-4" />
                            Ko'rikka yuborish
                          </Button>
                        ) : (
                          <p className="text-xs text-muted-foreground">
                            Barcha ijrochilar bajargandan so'ng ko'rikka
                            yuborish mumkin.
                          </p>
                        )}
                      </div>
                    )}

                    {canApproveNow && (
                      <div className="flex gap-2">
                        <Button
                          variant="default"
                          className="flex-1 gap-1 bg-emerald-600 hover:bg-emerald-700"
                          loading={approveMutation.isPending}
                          onClick={() => approveMutation.mutate(undefined)}
                        >
                          <MSIcon name="check" className="h-4 w-4" />
                          Tasdiqlash
                        </Button>
                        <Button
                          variant="destructive"
                          className="flex-1 gap-1"
                          disabled={rejectMutation.isPending}
                          onClick={() => {
                            setPrompt({ kind: "reject" });
                            setReasonText("");
                          }}
                        >
                          <MSIcon name="close" className="h-4 w-4" />
                          Rad etish
                        </Button>
                      </div>
                    )}

                    <div className="flex gap-2 flex-wrap">
                      {cancelEligible && (
                        <Button
                          variant="outline"
                          className="gap-1 text-rose-700 border-rose-200 hover:bg-rose-50"
                          disabled={cancelMutation.isPending}
                          onClick={() => {
                            setPrompt({ kind: "cancel" });
                            setReasonText("");
                          }}
                        >
                          <MSIcon name="block" className="h-4 w-4" />
                          Bekor qilish
                        </Button>
                      )}
                      {removalEligible && (
                        <Button
                          variant="outline"
                          className="gap-1"
                          disabled={removalMutation.isPending}
                          onClick={() => {
                            setPrompt({ kind: "removal" });
                            setReasonText("");
                          }}
                        >
                          <MSIcon name="person_remove" className="h-4 w-4" />
                          Olib tashlashni so'rash
                        </Button>
                      )}
                    </div>
                  </>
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
      {task && (
        <CreateTaskForm
          open={subTaskOpen}
          onClose={() => setSubTaskOpen(false)}
          parentTaskId={task.id}
          parentDeadline={task.deadline ?? null}
        />
      )}
      {task && (
        <TaskReviewDialog
          open={reviewOpen}
          onOpenChange={setReviewOpen}
          taskId={task.id}
          priority={task.priority}
          deadline={task.deadline}
        />
      )}
      <Dialog
        open={previewFile !== null}
        onOpenChange={(open) => !open && setPreviewFile(null)}
      >
        <DialogContent className="max-h-[92dvh] max-w-[96vw] overflow-auto p-4 sm:max-w-4xl">
          <DialogHeader>
            <DialogTitle className="pr-7 text-sm break-all">
              {previewFile?.filename}
            </DialogTitle>
          </DialogHeader>
          {previewFile && fileUrls[previewFile.id] ? (
            <img
              src={fileUrls[previewFile.id]}
              alt={previewFile.filename}
              className="mx-auto max-h-[75dvh] w-auto max-w-full object-contain"
            />
          ) : (
            <p className="py-10 text-center text-sm text-muted-foreground">
              Rasm yuklanmoqda…
            </p>
          )}
        </DialogContent>
      </Dialog>
    </Sheet>
  );
}

// samaradorlik-6fo.4: Gemini relevance score badge + reasoning on a response
// card (reviewer view). No i18n lib — inline Uzbek latin, per repo convention.
function RelevanceBadge({
  response,
  canReanalyze,
  reanalyzing,
  onReanalyze,
}: {
  response: TaskResponse;
  canReanalyze: boolean;
  reanalyzing: boolean;
  onReanalyze: () => void;
}) {
  const status = response.relevance_status ?? "pending";
  const score = response.relevance_score;
  const verdict = response.relevance_verdict;

  let chip: { label: string; className: string };
  if (status === "pending") {
    chip = {
      label: "Tahlil kutilmoqda…",
      className: "bg-muted text-muted-foreground border-0",
    };
  } else if (status === "failed") {
    chip = {
      label: "Tahlil mavjud emas",
      className: "bg-muted text-muted-foreground border-0",
    };
  } else if (verdict === "irrelevant") {
    chip = {
      label: `Mos emas · ${score ?? "?"}/100`,
      className: "bg-red-100 text-red-700 hover:bg-red-100 border-0",
    };
  } else {
    chip = {
      label: `Mos · ${score ?? "?"}/100`,
      className: "bg-emerald-100 text-emerald-700 hover:bg-emerald-100 border-0",
    };
  }

  return (
    <div className="space-y-1 pt-0.5">
      <div className="flex items-center gap-2">
        <Badge className={`text-[10px] ${chip.className}`}>{chip.label}</Badge>
        {canReanalyze && (
          <button
            type="button"
            disabled={reanalyzing}
            onClick={onReanalyze}
            className="text-[10px] text-primary hover:underline disabled:opacity-50"
          >
            {reanalyzing ? "Qayta tahlil…" : "Qayta tahlil qilish"}
          </button>
        )}
      </div>
      {status === "done" && response.relevance_reasoning && (
        <p className="text-[11px] text-muted-foreground whitespace-pre-wrap break-words">
          {response.relevance_reasoning}
        </p>
      )}
    </div>
  );
}
