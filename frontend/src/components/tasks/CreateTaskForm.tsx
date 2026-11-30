"use client";
import { useMemo, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { createTaskSchema, URGENT_MAX_HOURS, type CreateTaskInput } from "@hokimiyat/shared/validators/task";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { tasksApi, taskFlowApi, departmentsApi, taskSourcesApi, calendarApi } from "@hokimiyat/shared/api";
import type {
  User,
  Department,
  TaskSource,
  TaskType,
  TaskPriority,
  WorkloadCheck,
  WorkloadWarning,
  CalendarOverlap,
  CalendarOverlapSummary,
  RecurrenceType,
  TaskFormFieldType,
} from "@hokimiyat/shared/types";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { MSIcon } from "@/components/ui/ms-icon";
import { cn } from "@/lib/utils";

type FormValues = CreateTaskInput;

// ─── Recurrence sub-form ─────────────────────────────────────────────────────

interface RecurrenceSubForm {
  recurrence_type: RecurrenceType;
  time_of_day: string;   // "HH:MM" — appended with ":00" when sent to API
  day_of_week: number;   // 0=Mon..6=Sun, only used for weekly
  day_of_month: number;  // 1-31, only used for monthly/quarterly
  name: string;          // defaults to task title when blank
}

const DEFAULT_RECURRENCE: RecurrenceSubForm = {
  recurrence_type: "daily",
  time_of_day: "09:00",
  day_of_week: 0,
  day_of_month: 1,
  name: "",
};

const RECURRENCE_TYPE_OPTIONS: { value: RecurrenceType; label: string }[] = [
  { value: "daily", label: "Kunlik" },
  { value: "weekly", label: "Haftalik" },
  { value: "monthly", label: "Oylik" },
  { value: "quarterly", label: "Choraklik" },
];

// ─── Form-field builder (samaradorlik-3vu.4) ─────────────────────────────────

type SampleUploadState =
  | { status: "idle" }
  | { status: "uploading" }
  | { status: "done"; minio_key: string; filename: string }
  | { status: "error"; message: string };

interface FormFieldRow {
  /** Stable local key for React list rendering */
  _key: number;
  field_type: TaskFormFieldType;
  label: string;
  required: boolean;
  instructions: string;
  sample: SampleUploadState;
}

let _fieldKeyCounter = 0;

function makeFieldRow(): FormFieldRow {
  return {
    _key: ++_fieldKeyCounter,
    field_type: "number",
    label: "",
    required: true,
    instructions: "",
    sample: { status: "idle" },
  };
}

const DAY_OF_WEEK_LABELS = ["Du", "Se", "Ch", "Pa", "Ju", "Sh", "Ya"];

// TZ: <input type="datetime-local"> reads/writes LOCAL wall-clock. Convert a
// UTC/ISO instant to a "YYYY-MM-DDTHH:mm" local string so the max= clamp lines
// up with what the user types. Using .toISOString() here would clamp in UTC and
// drift by the local offset (Asia/Tashkent = +05:00 → 5h off).
function toLocalDatetimeValue(iso: string): string {
  const d = new Date(iso);
  const off = d.getTimezoneOffset() * 60_000;
  return new Date(d.getTime() - off).toISOString().slice(0, 16);
}

const TYPE_OPTIONS: { value: TaskType; label: string }[] = [
  { value: "simple", label: "Oddiy" },
  { value: "linked", label: "Bog'liq" },
  { value: "recurring", label: "Takrorlanuvchi" },
  { value: "urgent", label: "Tezkor" },
  { value: "team", label: "Jamoaviy" },
];

const PRIORITY_OPTIONS: { value: TaskPriority; label: string }[] = [
  { value: "high", label: "Yuqori" },
  { value: "medium", label: "O'rta" },
  { value: "low", label: "Past" },
];

export function CreateTaskForm({
  open,
  onClose,
  parentTaskId,
  parentDeadline,
  initialValues,
}: {
  open: boolean;
  onClose: () => void;
  // projects-rl1p: when present, this dialog spawns a sub-task under the
  // parent. parent_task_id is forwarded to the API; the deadline picker is
  // clamped client-side so the user can't pick beyond the parent window.
  parentTaskId?: string;
  parentDeadline?: string | null;
  // Voice pre-fill: caller must normalize deadline to "YYYY-MM-DDTHH:mm"
  // local format before passing — the input binds directly to datetime-local.
  initialValues?: Partial<CreateTaskInput>;
}) {
  const qc = useQueryClient();
  const [pendingValues, setPendingValues] = useState<FormValues | null>(null);
  const [workloadWarnings, setWorkloadWarnings] = useState<WorkloadWarning[]>([]);
  const [calendarWarnings, setCalendarWarnings] = useState<CalendarOverlapSummary[]>([]);
  const [preflightError, setPreflightError] = useState<string | null>(null);
  const [isPreflighting, setIsPreflighting] = useState(false);
  const [recurrenceSub, setRecurrenceSub] = useState<RecurrenceSubForm>(DEFAULT_RECURRENCE);
  const [recurrenceError, setRecurrenceError] = useState<string | null>(null);
  // samaradorlik-3vu.4: optional shablon forma state.
  const [formFieldsEnabled, setFormFieldsEnabled] = useState(false);
  const [formFields, setFormFields] = useState<FormFieldRow[]>([]);
  const [formFieldsError, setFormFieldsError] = useState<string | null>(null);
  const sampleFileInputRefs = useRef<Map<number, HTMLInputElement | null>>(new Map());

  // projects-o9i1: assignee options are gated by the admin task-flow policy
  // (department-head scoping, level band, creator exclusion). Backend
  // re-validates on submit; this just keeps the picker in sync.
  const { data: users } = useQuery({
    queryKey: ["assignable-users"],
    queryFn: () => taskFlowApi.assignableUsers().then((r) => r.data as User[]),
  });

  const { data: departments } = useQuery({
    queryKey: ["departments"],
    queryFn: () => departmentsApi.list().then((r) => r.data as Department[]),
  });

  const { data: taskSources } = useQuery({
    queryKey: ["task-sources"],
    queryFn: () => taskSourcesApi.list().then((r) => r.data as TaskSource[]),
  });

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
    setValue,
    watch,
  } = useForm<FormValues>({
    resolver: zodResolver(createTaskSchema),
    defaultValues: {
      type: "simple",
      priority: "medium",
      assignee_ids: [],
      supervisor_ids: [],
      department_id: "",
      source_id: "",
      ...initialValues,
    },
  });

  const selectedAssignees = watch("assignee_ids") ?? [];
  const selectedSupervisors = watch("supervisor_ids") ?? [];
  const [peopleSearch, setPeopleSearch] = useState("");
  const people = useMemo(() => {
    const needle = peopleSearch.trim().toLocaleLowerCase();
    if (!needle) return users ?? [];
    return (users ?? []).filter((user) =>
      `${user.full_name} ${user.job_title ?? ""} ${user.role}`.toLocaleLowerCase().includes(needle),
    );
  }, [peopleSearch, users]);
  const currentType = watch("type");
  const currentPriority = watch("priority");
  const currentDepartment = watch("department_id") ?? "";
  const currentSource = watch("source_id") ?? "";

  const mutation = useMutation({
    mutationFn: (body: FormValues) => {
      const payload: Record<string, unknown> = {
        title: body.title,
        description: body.description || undefined,
        type: body.type,
        priority: body.priority,
        assignee_ids: body.assignee_ids,
        supervisor_ids: body.supervisor_ids,
        department_id: body.department_id || undefined,
        source_id: body.source_id || undefined,
        deadline: body.deadline ? new Date(body.deadline).toISOString() : undefined,
        tags: body.tags_csv
          ? body.tags_csv.split(",").map((t) => t.trim()).filter(Boolean)
          : [],
      };
      if (parentTaskId) payload.parent_task_id = parentTaskId;

      if (body.type === "recurring") {
        // Format time_of_day as "HH:MM:SS" — Pydantic `time` requires seconds.
        const tod = recurrenceSub.time_of_day.length === 5
          ? `${recurrenceSub.time_of_day}:00`
          : recurrenceSub.time_of_day;

        const recurrence: Record<string, unknown> = {
          name: recurrenceSub.name.trim() || body.title,
          timezone: "Asia/Tashkent",
          active: true,
          recurrence_type: recurrenceSub.recurrence_type,
          time_of_day: tod,
        };
        if (recurrenceSub.recurrence_type === "weekly") {
          recurrence.day_of_week = recurrenceSub.day_of_week;
        }
        if (
          recurrenceSub.recurrence_type === "monthly" ||
          recurrenceSub.recurrence_type === "quarterly"
        ) {
          recurrence.day_of_month = recurrenceSub.day_of_month;
        }
        payload.recurrence = recurrence;
      }

      // samaradorlik-3vu.4: include form_fields when the creator defined them.
      if (formFieldsEnabled && formFields.length > 0) {
        payload.form_fields = formFields.map((row, idx) => ({
          field_type: row.field_type,
          label: row.label.trim(),
          order: idx,
          required: row.required,
          ...(row.field_type === "file" && row.sample.status === "done"
            ? {
                sample_file_minio_key: row.sample.minio_key,
                sample_file_name: row.sample.filename,
              }
            : {}),
          instructions: row.instructions.trim() || undefined,
        }));
      }

      return tasksApi.create(payload);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      if (parentTaskId) {
        // projects-rl1p: refresh parent's children list immediately.
        qc.invalidateQueries({ queryKey: ["task", parentTaskId, "children"] });
      }
      setPendingValues(null);
      setWorkloadWarnings([]);
      setCalendarWarnings([]);
      setRecurrenceSub(DEFAULT_RECURRENCE);
      setRecurrenceError(null);
      setFormFieldsEnabled(false);
      setFormFields([]);
      setFormFieldsError(null);
      reset();
      onClose();
    },
  });

  // samaradorlik-3vu.4: eagerly upload a sample file for a FILE-type field.
  async function onSampleFilePicked(rowKey: number, file: File | null) {
    if (!file) return;
    setFormFields((prev) =>
      prev.map((r) =>
        r._key === rowKey ? { ...r, sample: { status: "uploading" } } : r,
      ),
    );
    try {
      const res = await tasksApi.uploadSampleFile(file);
      const { minio_key, filename } = res.data as { minio_key: string; filename: string };
      setFormFields((prev) =>
        prev.map((r) =>
          r._key === rowKey
            ? { ...r, sample: { status: "done", minio_key, filename } }
            : r,
        ),
      );
    } catch (err) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Fayl yuklanmadi";
      setFormFields((prev) =>
        prev.map((r) =>
          r._key === rowKey
            ? { ...r, sample: { status: "error", message: msg } }
            : r,
        ),
      );
    } finally {
      // Clear the file input so the same file can be re-selected after an error.
      const inp = sampleFileInputRefs.current.get(rowKey);
      if (inp) inp.value = "";
    }
  }

  const runPreflight = async (values: FormValues) => {
    setPreflightError(null);
    setRecurrenceError(null);
    setFormFieldsError(null);

    // samaradorlik-3vu.4: validate form fields before preflight.
    if (formFieldsEnabled && formFields.length > 0) {
      for (const row of formFields) {
        if (!row.label.trim()) {
          setFormFieldsError("Barcha field'larga nom kiriting");
          return;
        }
        if (row.field_type === "file" && row.sample.status === "uploading") {
          setFormFieldsError(
            "Namuna fayl yuklanishini kuting yoki olib tashlang",
          );
          return;
        }
      }
    }

    if (values.type === "recurring") {
      if (!recurrenceSub.time_of_day) {
        setRecurrenceError("Vaqtni kiriting");
        return;
      }
      if (
        recurrenceSub.recurrence_type === "weekly" &&
        (recurrenceSub.day_of_week < 0 || recurrenceSub.day_of_week > 6)
      ) {
        setRecurrenceError("Hafta kunini tanlang");
        return;
      }
      if (
        (recurrenceSub.recurrence_type === "monthly" ||
          recurrenceSub.recurrence_type === "quarterly") &&
        (recurrenceSub.day_of_month < 1 || recurrenceSub.day_of_month > 31)
      ) {
        setRecurrenceError("Oyning sanasini kiriting (1—31)");
        return;
      }
    }

    setIsPreflighting(true);
    try {
      const workloadPromise = tasksApi
        .workloadCheck(values.assignee_ids)
        .then((r) => r.data as WorkloadCheck);

      let calendarPromise: Promise<CalendarOverlapSummary[]> = Promise.resolve([]);
      if (values.deadline) {
        const deadlineIso = new Date(values.deadline).toISOString();
        const fromIso = new Date().toISOString();
        const userById = new Map((users ?? []).map((u) => [u.id, u]));
        calendarPromise = Promise.all(
          values.assignee_ids.map((uid) =>
            calendarApi
              .overlap({ user_id: uid, from: fromIso, to: deadlineIso })
              .then((r) => r.data as CalendarOverlap)
              .then<CalendarOverlapSummary>((data) => ({
                user_id: uid,
                full_name: userById.get(uid)?.full_name ?? "",
                conflicts: data.conflicts,
              })),
          ),
        ).then((list) => list.filter((s) => s.conflicts.length > 0));
      }

      const [workload, calendar] = await Promise.all([workloadPromise, calendarPromise]);

      if (workload.entries.length > 0 || calendar.length > 0) {
        setWorkloadWarnings(workload.entries);
        setCalendarWarnings(calendar);
        setPendingValues(values);
      } else {
        mutation.mutate(values);
      }
    } catch (err) {
      setPreflightError(
        err instanceof Error ? err.message : "Tekshiruv xatosi",
      );
    } finally {
      setIsPreflighting(false);
    }
  };

  const onSubmit = handleSubmit((values) => runPreflight(values));

  const confirmProceed = () => {
    if (pendingValues) mutation.mutate(pendingValues);
  };

  const cancelWorkloadDialog = () => {
    setPendingValues(null);
    setWorkloadWarnings([]);
    setCalendarWarnings([]);
  };

  const showWarningDialog =
    workloadWarnings.length > 0 || calendarWarnings.length > 0;

  const toggleAssignee = (id: string) => {
    const next = selectedAssignees.includes(id)
      ? selectedAssignees.filter((x) => x !== id)
      : [...selectedAssignees, id];
    setValue("assignee_ids", next, { shouldValidate: true });
  };
  const toggleSupervisor = (id: string) => {
    const next = selectedSupervisors.includes(id)
      ? selectedSupervisors.filter((x) => x !== id)
      : [...selectedSupervisors, id];
    setValue("supervisor_ids", next, { shouldValidate: true });
  };

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="w-[calc(100vw-1rem)] max-w-lg max-h-[90vh] overflow-y-auto p-4 sm:p-6">
        <DialogHeader>
          <DialogTitle>Yangi topshiriq</DialogTitle>
        </DialogHeader>

        <form onSubmit={onSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="title">Sarlavha *</Label>
            <Input id="title" placeholder="Topshiriq nomi" {...register("title")} />
            {errors.title && <p className="text-xs text-destructive">{errors.title.message}</p>}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="description">Tavsif</Label>
            <Textarea id="description" rows={3} placeholder="Batafsil..." {...register("description")} />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label>Tur</Label>
              <Select
                value={currentType}
                onValueChange={(v) => setValue("type", v as TaskType, { shouldValidate: true })}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {TYPE_OPTIONS.map((o) => (
                    <SelectItem key={o.value} value={o.value}>
                      {o.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1.5">
              <Label>Ustunlik</Label>
              <Select
                value={currentPriority}
                onValueChange={(v) =>
                  setValue("priority", v as TaskPriority, { shouldValidate: true })
                }
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {PRIORITY_OPTIONS.map((o) => (
                    <SelectItem key={o.value} value={o.value}>
                      {o.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="space-y-1.5">
            <Label>Bo'lim</Label>
            <Select
              value={currentDepartment || "__none__"}
              onValueChange={(v) =>
                setValue("department_id", v === "__none__" ? "" : v, { shouldValidate: true })
              }
            >
              <SelectTrigger>
                <SelectValue placeholder="— tanlanmagan —" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="__none__">— tanlanmagan —</SelectItem>
                {(departments ?? []).map((d) => (
                  <SelectItem key={d.id} value={d.id}>
                    {d.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1.5">
            <Label>Manba</Label>
            <Select
              value={currentSource || "__none__"}
              onValueChange={(v) =>
                setValue("source_id", v === "__none__" ? "" : v, { shouldValidate: true })
              }
            >
              <SelectTrigger>
                <SelectValue placeholder="— tanlanmagan —" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="__none__">— tanlanmagan —</SelectItem>
                {(taskSources ?? []).map((s) => (
                  <SelectItem key={s.id} value={s.id}>
                    {s.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-1.5">
            <Label>
              Ijrochilar *{" "}
              {selectedAssignees.length > 0 && (
                <span className="text-muted-foreground font-normal">
                  ({selectedAssignees.length} tanlandi)
                </span>
              )}
            </Label>
            <Input value={peopleSearch} onChange={(event) => setPeopleSearch(event.target.value)} placeholder="Ism yoki lavozim bo'yicha qidiring" />
            <div className="max-h-48 overflow-y-auto rounded-md border p-1 space-y-0.5">
              {people.map((u) => {
                const checked = selectedAssignees.includes(u.id);
                return (
                  <label
                    key={u.id}
                    className="flex items-center gap-2 px-2 min-h-11 hover:bg-muted/50 rounded cursor-pointer text-sm"
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleAssignee(u.id)}
                      className="h-4 w-4 rounded border-input text-primary focus:ring-ring"
                    />
                    <span className="truncate">{u.full_name}</span>
                    <span className="text-xs text-muted-foreground ml-auto shrink-0">{u.role}</span>
                  </label>
                );
              })}
            </div>
            {errors.assignee_ids && (
              <p className="text-xs text-destructive">{errors.assignee_ids.message}</p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label>Nazoratchilar <span className="font-normal text-muted-foreground">(ixtiyoriy)</span></Label>
            {selectedSupervisors.length > 0 && <div className="flex flex-wrap gap-1">{selectedSupervisors.map((id) => { const user = (users ?? []).find((item) => item.id === id); return <button key={id} type="button" onClick={() => toggleSupervisor(id)} className="rounded-full bg-violet-100 px-2 py-1 text-xs text-violet-800">{user?.full_name ?? id} ×</button>; })}</div>}
            <div className="max-h-40 overflow-y-auto rounded-md border p-1 space-y-0.5">
              {people.map((u) => <label key={u.id} className="flex items-center gap-2 px-2 min-h-10 hover:bg-muted/50 rounded cursor-pointer text-sm"><input type="checkbox" checked={selectedSupervisors.includes(u.id)} onChange={() => toggleSupervisor(u.id)} className="h-4 w-4" /><span className="truncate">{u.full_name}</span><span className="ml-auto text-xs text-muted-foreground">{u.job_title ?? u.role}</span></label>)}
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="deadline">
              Deadline
              {currentType === "urgent" && (
                <span className="ml-1.5 text-xs text-destructive font-normal">
                  (≤ {URGENT_MAX_HOURS} soat)
                </span>
              )}
              {parentDeadline && (
                <span className="ml-1.5 text-xs text-muted-foreground font-normal">
                  (Ota topshiriq deadline ichida bo'lishi shart)
                </span>
              )}
            </Label>
            <Input
              id="deadline"
              type="datetime-local"
              max={
                parentDeadline
                  ? toLocalDatetimeValue(parentDeadline)
                  : undefined
              }
              {...register("deadline")}
            />
            {errors.deadline && (
              <p className="text-xs text-destructive">{errors.deadline.message}</p>
            )}
            {currentType === "urgent" && !errors.deadline && (
              <p className="text-xs text-muted-foreground inline-flex items-center gap-1">
                <MSIcon name="bolt" className="h-3 w-3" />
                Tezkor: bo'sh qoldirsangiz, {URGENT_MAX_HOURS}h avtomatik o'rnatiladi
              </p>
            )}
          </div>

          {currentType === "recurring" && (
            <div className="space-y-3 rounded-md border bg-muted/30 p-3">
              <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
                Takrorlanish sozlamalari
              </p>

              {/* Recurrence type — segmented control */}
              <div className="space-y-1.5">
                <Label className="text-xs">Tur</Label>
                <div className="flex rounded-md border overflow-hidden">
                  {RECURRENCE_TYPE_OPTIONS.map(({ value, label }) => (
                    <label
                      key={value}
                      className={cn(
                        "flex-1 text-center text-xs font-medium py-2 cursor-pointer transition-colors select-none",
                        recurrenceSub.recurrence_type === value
                          ? "bg-primary text-primary-foreground"
                          : "hover:bg-muted/60",
                      )}
                    >
                      <input
                        type="radio"
                        name="recurrence_type"
                        value={value}
                        checked={recurrenceSub.recurrence_type === value}
                        onChange={() =>
                          setRecurrenceSub({ ...recurrenceSub, recurrence_type: value })
                        }
                        className="sr-only"
                      />
                      {label}
                    </label>
                  ))}
                </div>
              </div>

              {/* Weekly: day-of-week picker */}
              {recurrenceSub.recurrence_type === "weekly" && (
                <div className="space-y-1.5">
                  <Label className="text-xs">Kun</Label>
                  <div className="flex gap-1">
                    {DAY_OF_WEEK_LABELS.map((day, i) => (
                      <button
                        key={i}
                        type="button"
                        onClick={() =>
                          setRecurrenceSub({ ...recurrenceSub, day_of_week: i })
                        }
                        className={cn(
                          "flex-1 text-xs py-1.5 rounded border font-medium transition-colors",
                          recurrenceSub.day_of_week === i
                            ? "bg-primary text-primary-foreground border-primary"
                            : "hover:bg-muted/60 border-input",
                        )}
                      >
                        {day}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Monthly / quarterly: day-of-month picker */}
              {(recurrenceSub.recurrence_type === "monthly" ||
                recurrenceSub.recurrence_type === "quarterly") && (
                <div className="space-y-1.5">
                  <Label htmlFor="rec-day-of-month" className="text-xs">
                    Oyning sanasi (1—31)
                  </Label>
                  <Input
                    id="rec-day-of-month"
                    type="number"
                    min={1}
                    max={31}
                    value={recurrenceSub.day_of_month}
                    onChange={(e) =>
                      setRecurrenceSub({
                        ...recurrenceSub,
                        day_of_month: Math.min(31, Math.max(1, parseInt(e.target.value || "1", 10))),
                      })
                    }
                  />
                </div>
              )}

              {/* Time of day — always shown */}
              <div className="space-y-1.5">
                <Label htmlFor="rec-time" className="text-xs">Vaqt</Label>
                <Input
                  id="rec-time"
                  type="time"
                  value={recurrenceSub.time_of_day}
                  onChange={(e) =>
                    setRecurrenceSub({ ...recurrenceSub, time_of_day: e.target.value })
                  }
                />
              </div>

              {/* Optional recurrence name */}
              <div className="space-y-1.5">
                <Label htmlFor="rec-name" className="text-xs">
                  Takrorlanish nomi{" "}
                  <span className="text-muted-foreground font-normal">(bo'sh qoldirilsa, sarlavhadan olinadi)</span>
                </Label>
                <Input
                  id="rec-name"
                  placeholder="Masalan: Haftalik hisobot"
                  value={recurrenceSub.name}
                  onChange={(e) =>
                    setRecurrenceSub({ ...recurrenceSub, name: e.target.value })
                  }
                />
              </div>

              {recurrenceError && (
                <p className="text-xs text-destructive bg-destructive/10 border border-destructive/30 rounded px-3 py-2">
                  {recurrenceError}
                </p>
              )}
            </div>
          )}

          <div className="space-y-1.5">
            <Label htmlFor="tags">Teglar (vergul bilan)</Label>
            <Input id="tags" placeholder="hujjat, muhim, 2026" {...register("tags_csv")} />
          </div>

          {/* samaradorlik-3vu.4: optional shablon forma section */}
          <div className="space-y-2">
            <label className="flex items-center gap-2 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={formFieldsEnabled}
                onChange={(e) => {
                  setFormFieldsEnabled(e.target.checked);
                  if (!e.target.checked) {
                    setFormFields([]);
                    setFormFieldsError(null);
                  }
                }}
                className="h-4 w-4 rounded border-input text-primary focus:ring-ring"
              />
              <span className="text-sm font-medium">
                Natija uchun shablon forma qo'shish
              </span>
            </label>

            {formFieldsEnabled && (
              <div className="space-y-3 rounded-md border bg-muted/30 p-3">
                <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
                  Shablon forma field'lari
                </p>

                {formFields.map((row) => (
                  <FormFieldBuilderRow
                    key={row._key}
                    row={row}
                    sampleInputRef={(el) =>
                      sampleFileInputRefs.current.set(row._key, el)
                    }
                    onChange={(patch) =>
                      setFormFields((prev) =>
                        prev.map((r) =>
                          r._key === row._key ? { ...r, ...patch } : r,
                        ),
                      )
                    }
                    onSampleFilePicked={(file) =>
                      onSampleFilePicked(row._key, file)
                    }
                    onRemove={() =>
                      setFormFields((prev) =>
                        prev.filter((r) => r._key !== row._key),
                      )
                    }
                  />
                ))}

                <button
                  type="button"
                  onClick={() => setFormFields((prev) => [...prev, makeFieldRow()])}
                  className="flex items-center gap-1.5 text-xs font-medium text-primary hover:underline py-1"
                >
                  <MSIcon name="add" className="h-3.5 w-3.5" />
                  Field qo'shish
                </button>

                {formFieldsError && (
                  <p className="text-xs text-destructive bg-destructive/10 border border-destructive/30 rounded px-3 py-2">
                    {formFieldsError}
                  </p>
                )}
              </div>
            )}
          </div>

          {mutation.isError && (
            <p className="text-xs text-destructive bg-destructive/10 border border-destructive/30 rounded px-3 py-2">
              Xatolik: {(mutation.error as Error)?.message ?? "noma'lum"}
            </p>
          )}

          {preflightError && (
            <p className="text-xs text-destructive bg-destructive/10 border border-destructive/30 rounded px-3 py-2">
              Tekshiruv xatosi: {preflightError}
            </p>
          )}

          <DialogFooter className="gap-2 sm:gap-2">
            <Button type="button" variant="ghost" onClick={onClose}>
              Bekor
            </Button>
            <Button
              type="submit"
              loading={isSubmitting || mutation.isPending || isPreflighting}
            >
              {mutation.isPending || isPreflighting
                ? "Yaratilmoqda..."
                : "Yaratish"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>

      <Dialog
        open={showWarningDialog}
        onOpenChange={(v) => !v && cancelWorkloadDialog()}
      >
        <DialogContent className="w-[calc(100vw-1rem)] max-w-md max-h-[90vh] overflow-y-auto p-4 sm:p-6">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <MSIcon name="warning" className="h-5 w-5 text-amber-500" />
              Yuklanish va kalendar nazorati
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-4 text-sm">
            {workloadWarnings.length > 0 && (
              <div className="space-y-2">
                <p className="text-muted-foreground">
                  Quyidagi ijrochi(lar) allaqachon 4+ faol topshiriqqa ega:
                </p>
                <ul className="space-y-1 rounded-md border bg-amber-50 dark:bg-amber-950/20 px-3 py-2">
                  {workloadWarnings.map((w) => (
                    <li key={w.user_id} className="flex justify-between">
                      <span>{w.full_name}</span>
                      <span className="font-medium text-amber-700 dark:text-amber-400">
                        {w.active_count} faol
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {calendarWarnings.length > 0 && (
              <div className="space-y-2">
                <p className="text-muted-foreground flex items-center gap-1.5">
                  <MSIcon name="event" className="h-4 w-4" />
                  Deadline oralig'ida mavjud topshiriqlar bilan to'qnashuv:
                </p>
                <ul className="space-y-2 rounded-md border bg-amber-50 dark:bg-amber-950/20 px-3 py-2">
                  {calendarWarnings.map((entry) => (
                    <li key={entry.user_id} className="space-y-1">
                      <div className="font-medium">
                        {entry.full_name}{" "}
                        <span className="text-xs text-muted-foreground font-normal">
                          ({entry.conflicts.length} to'qnashuv)
                        </span>
                      </div>
                      <ul className="pl-3 space-y-0.5 text-xs text-muted-foreground">
                        {entry.conflicts.slice(0, 5).map((c) => (
                          <li
                            key={c.task_id}
                            className="flex justify-between gap-2"
                          >
                            <span className="truncate">{c.title}</span>
                            <span className="shrink-0 tabular-nums">
                              {new Date(c.deadline).toLocaleString()}
                            </span>
                          </li>
                        ))}
                        {entry.conflicts.length > 5 && (
                          <li className="italic">
                            +{entry.conflicts.length - 5} boshqa...
                          </li>
                        )}
                      </ul>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <p className="text-muted-foreground">Davom etasizmi?</p>
          </div>
          <DialogFooter className="gap-2 sm:gap-2">
            <Button type="button" variant="ghost" onClick={cancelWorkloadDialog}>
              Bekor
            </Button>
            <Button
              type="button"
              onClick={confirmProceed}
              loading={mutation.isPending}
            >
              {mutation.isPending ? "Yaratilmoqda..." : "Davom etish"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Dialog>
  );
}

// ─── FormFieldBuilderRow (samaradorlik-3vu.4) ────────────────────────────────
// Renders a single row in the shablon forma builder. Extracted as a component
// to keep the parent's JSX readable and to scope the hidden file input.

const FIELD_TYPE_OPTIONS: { value: TaskFormFieldType; label: string }[] = [
  { value: "number", label: "Raqamli" },
  { value: "file", label: "Fayl" },
];

function FormFieldBuilderRow({
  row,
  sampleInputRef,
  onChange,
  onSampleFilePicked,
  onRemove,
}: {
  row: FormFieldRow;
  sampleInputRef: (el: HTMLInputElement | null) => void;
  onChange: (patch: Partial<FormFieldRow>) => void;
  onSampleFilePicked: (file: File | null) => void;
  onRemove: () => void;
}) {
  return (
    <div className="space-y-2 rounded-md border bg-background/60 p-3 relative">
      {/* Remove row */}
      <button
        type="button"
        onClick={onRemove}
        className="absolute top-2 right-2 text-muted-foreground hover:text-destructive"
        aria-label="Olib tashlash"
      >
        <MSIcon name="delete" className="h-3.5 w-3.5" />
      </button>

      {/* Type segmented control — same pattern as recurrence type */}
      <div className="space-y-1.5">
        <Label className="text-xs">Tur</Label>
        <div className="flex rounded-md border overflow-hidden w-fit">
          {FIELD_TYPE_OPTIONS.map(({ value, label }) => (
            <label
              key={value}
              className={cn(
                "px-3 text-xs font-medium py-1.5 cursor-pointer transition-colors select-none",
                row.field_type === value
                  ? "bg-primary text-primary-foreground"
                  : "hover:bg-muted/60",
              )}
            >
              <input
                type="radio"
                name={`field-type-${row._key}`}
                value={value}
                checked={row.field_type === value}
                onChange={() => onChange({ field_type: value })}
                className="sr-only"
              />
              {label}
            </label>
          ))}
        </div>
      </div>

      {/* Label input */}
      <div className="space-y-1.5 pr-6">
        <Label htmlFor={`field-label-${row._key}`} className="text-xs">
          Nom *
        </Label>
        <Input
          id={`field-label-${row._key}`}
          value={row.label}
          onChange={(e) => onChange({ label: e.target.value })}
          placeholder="Masalan: Soliq summasi"
          className="text-sm"
        />
      </div>

      {/* Required checkbox */}
      <label className="flex items-center gap-2 cursor-pointer select-none text-xs">
        <input
          type="checkbox"
          checked={row.required}
          onChange={(e) => onChange({ required: e.target.checked })}
          className="h-3.5 w-3.5 rounded border-input text-primary focus:ring-ring"
        />
        Majburiy
      </label>

      {/* FILE-specific: sample file + instructions */}
      {row.field_type === "file" && (
        <div className="space-y-2 pt-1">
          {/* Sample file upload */}
          <div className="space-y-1.5">
            <Label className="text-xs">
              Namuna fayl{" "}
              <span className="text-muted-foreground font-normal">(ixtiyoriy)</span>
            </Label>
            {row.sample.status === "idle" && (
              <button
                type="button"
                className="flex items-center gap-1.5 text-xs text-primary hover:underline"
                onClick={() => {
                  const el = document.getElementById(`sample-input-${row._key}`) as HTMLInputElement | null;
                  el?.click();
                }}
              >
                <MSIcon name="upload_file" className="h-3.5 w-3.5" />
                Yuklash
              </button>
            )}
            {row.sample.status === "uploading" && (
              <span className="text-xs text-muted-foreground">Yuklanmoqda…</span>
            )}
            {row.sample.status === "done" && (
              <div className="flex items-center gap-2 text-xs">
                <MSIcon name="description" className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
                <span className="truncate flex-1">{row.sample.filename}</span>
                <button
                  type="button"
                  className="text-muted-foreground hover:text-destructive shrink-0"
                  onClick={() => onChange({ sample: { status: "idle" } })}
                  aria-label="O'chirish"
                >
                  <MSIcon name="close" className="h-3 w-3" />
                </button>
              </div>
            )}
            {row.sample.status === "error" && (
              <div className="space-y-1">
                <p className="text-xs text-destructive">{row.sample.message}</p>
                <button
                  type="button"
                  className="text-xs text-primary hover:underline"
                  onClick={() => {
                    onChange({ sample: { status: "idle" } });
                    const el = document.getElementById(`sample-input-${row._key}`) as HTMLInputElement | null;
                    el?.click();
                  }}
                >
                  Qayta urinish
                </button>
              </div>
            )}
            <input
              id={`sample-input-${row._key}`}
              ref={sampleInputRef}
              type="file"
              className="hidden"
              onChange={(e) => onSampleFilePicked(e.currentTarget.files?.[0] ?? null)}
            />
          </div>

          {/* Instructions textarea */}
          <div className="space-y-1.5">
            <Label htmlFor={`field-instr-${row._key}`} className="text-xs">
              Instruksiya{" "}
              <span className="text-muted-foreground font-normal">(xodimga ko'rsatiladigan yo'riqnoma)</span>
            </Label>
            <Textarea
              id={`field-instr-${row._key}`}
              value={row.instructions}
              onChange={(e) => onChange({ instructions: e.target.value })}
              rows={2}
              placeholder="Masalan: A ustuniga oy, B ustuniga summani kiriting..."
              className="text-xs"
            />
          </div>
        </div>
      )}
    </div>
  );
}
