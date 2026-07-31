"use client";

/**
 * DraftTaskRow — bitta ajratilgan topshiriq.
 *
 * Bitta murojaatdan bir nechta topshiriq chiqishi mumkin, shuning uchun har
 * biri ALOHIDA qator: mustaqil tahrirlanadi, mustaqil o'chiriladi va o'z
 * ijrochisiga mustaqil yo'naltiriladi.
 *
 * Amallar KO'RINIB turadi — `Tahrirlash` va `O'chirish` tugmalari qatorning
 * o'zida, hover ostida ham, "..." menyusida ham emas. Xodim AI chiqarganini
 * vaqt tig'izligida tuzatyapti; tugmani qidirishga majbur qilish nuqson.
 *
 * `ASL MUROJAAT` bu yerda ko'rsatilmaydi — u submissionga tegishli, har bir
 * topshiriqqa emas, shuning uchun guruh boshida bir marta turadi.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { MSIcon } from "@/components/ui/ms-icon";
import {
  deleteDraftTask,
  routeDraftTask,
  updateDraftTask,
  type DraftGroup,
  type DraftTask,
} from "@/lib/assistantApi";

import { AssigneePicker, type PickedUser } from "./AssigneePicker";
import { S } from "./strings";

/** `datetime-local` maydoni mahalliy devor vaqtini kutadi, ISO ni emas. */
function toLocalInput(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

const PRIORITY_LABEL: Record<string, string> = {
  high: S.priorityHigh,
  medium: S.priorityMedium,
  low: S.priorityLow,
};

export function DraftTaskRow({
  draftId,
  task,
  index,
  assignees,
  onAssignees,
  onEdits,
  onTaskChanged,
  onGroupChanged,
}: {
  draftId: string;
  task: DraftTask;
  index: number;
  assignees: string[];
  onAssignees: (ids: string[]) => void;
  /** Joriy (saqlanmagan) tahrirlarni guruhga bildiradi — "Hammasini
   *  yo'naltirish" ular bilan birga yuborishi uchun. */
  onEdits: (edits: {
    title: string;
    description: string;
    priority: string;
    deadline: string;
    dirty: boolean;
  }) => void;
  onTaskChanged: (next: DraftTask) => void;
  onGroupChanged: (next: DraftGroup) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(task.title ?? "");
  const [description, setDescription] = useState(task.description ?? "");
  const [priority, setPriority] = useState(task.priority || "medium");
  const [deadline, setDeadline] = useState(toLocalInput(task.deadline));
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const known: PickedUser[] = useMemo(
    () => task.assignees.map((a) => ({ id: a.id, full_name: a.full_name })),
    [task.assignees],
  );

  const hasExecutor = assignees.length > 0;
  // AI taklifimi yoki xodim tanladimi — bir qarashda ajralishi shart.
  const byAi = task.suggested_by_ai && hasExecutor;

  // Har bir o'zgarishda guruhga xabar beramiz. `dirty` — serverdagi qiymatdan
  // farq bormi: shu bayroq "saqlanmagan tahrir bor" ogohlantirishini yoqadi.
  const dirty =
    title !== (task.title ?? "") ||
    description !== (task.description ?? "") ||
    priority !== (task.priority || "medium") ||
    deadline !== toLocalInput(task.deadline);

  /**
   * Tahrirlarni guruhga bildirish.
   *
   * `onEdits` ni REF orqali o'qiymiz va bog'liqliklardan CHIQARAMIZ. Ota
   * komponent uni JSX ichида inline strelka funksiya sifatida uzatadi, ya'ni
   * u har renderda yangi qiymat bo'ladi. Agar u bog'liqlik bo'lsa:
   *
   *   effekt ishlaydi -> onEdits -> setEdits (har safar YANGI obyekt)
   *   -> guruh qayta render -> yangi onEdits -> effekt yana ishlaydi -> ...
   *
   * Bu cheksiz sikl. U "Maximum update depth exceeded" xatosini BERMAYDI,
   * chunki passiv effekt ichida yuz beradi — shunchaki sahifa jimgina
   * qotadi. O'lchangan holat: tegilmagan sahifada 2 soniyada ~39 000 DOM
   * mutatsiyasi va `setTimeout` o'tkazuvchanligi 231 ga tushishi; sahifadan
   * chiqish uchun bosilgan havola ham ishlamay qolgan.
   */
  const onEditsRef = useRef(onEdits);
  useEffect(() => {
    onEditsRef.current = onEdits;
  });

  useEffect(() => {
    onEditsRef.current({ title, description, priority, deadline, dirty });
  }, [title, description, priority, deadline, dirty]);

  const run = useCallback(async (fn: () => Promise<void>, okMessage?: string) => {
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      await fn();
      if (okMessage) setMsg(okMessage);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Xatolik");
    } finally {
      setBusy(false);
    }
  }, []);

  const body = () => ({
    version: task.version,
    title: title.trim() || null,
    description: description.trim() || null,
    priority,
    deadline: deadline ? new Date(deadline).toISOString() : null,
    assignee_ids: assignees,
  });

  return (
    <div className="rounded-lg border bg-background p-3">
      {/* Sarlavha qatori + KO'RINADIGAN amallar */}
      <div className="mb-2.5 flex items-center gap-2">
        <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-muted px-1.5 text-[11px] font-semibold text-muted-foreground">
          {index + 1}
        </span>
        <span className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
          {S.taskRowTitle(index + 1)}
        </span>

        {dirty && (
          <span className="inline-flex items-center gap-1 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
            <MSIcon name="edit" className="h-3 w-3" aria-hidden="true" />
            {S.rowUnsaved}
          </span>
        )}

        <div className="ml-auto flex items-center gap-1.5">
          <button
            type="button"
            disabled={busy}
            onClick={() => setEditing((v) => !v)}
            className="inline-flex h-8 items-center gap-1 rounded-md border px-2.5 text-xs font-semibold transition-colors hover:bg-muted disabled:opacity-50"
          >
            <MSIcon
              name={editing ? "check" : "edit"}
              className="h-3.5 w-3.5"
              aria-hidden="true"
            />
            {editing ? S.rowEditDone : S.rowEdit}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => setConfirmDelete(true)}
            className="inline-flex h-8 items-center gap-1 rounded-md border border-destructive/40 px-2.5 text-xs font-semibold text-destructive transition-colors hover:bg-destructive/10 disabled:opacity-50"
          >
            <MSIcon name="delete" className="h-3.5 w-3.5" aria-hidden="true" />
            {S.rowDelete}
          </button>
        </div>
      </div>

      {confirmDelete && (
        <div className="mb-3 rounded-md border border-destructive/40 bg-destructive/5 p-3">
          <p className="text-xs leading-relaxed text-destructive">{S.taskDeleteConfirm}</p>
          <div className="mt-2 flex gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  const group = await deleteDraftTask(draftId, task.id);
                  setConfirmDelete(false);
                  onGroupChanged(group);
                }, S.taskDeleted)
              }
              className="inline-flex h-8 items-center rounded-md bg-destructive px-3 text-xs font-semibold text-destructive-foreground disabled:opacity-50"
            >
              {S.confirmYes}
            </button>
            <button
              type="button"
              onClick={() => setConfirmDelete(false)}
              className="inline-flex h-8 items-center rounded-md border px-3 text-xs font-semibold"
            >
              {S.confirmNo}
            </button>
          </div>
        </div>
      )}

      {/* Maydonlar — tahrir rejimida input, aks holda o'qish uchun matn */}
      {editing ? (
        <div className="space-y-2.5">
          <Labelled label={S.draftTitle}>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              disabled={busy}
              className="w-full rounded-md border px-3 py-2 text-sm disabled:opacity-60"
            />
          </Labelled>
          <Labelled label={S.draftDescription}>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              disabled={busy}
              rows={2}
              className="w-full resize-y rounded-md border px-3 py-2 text-sm disabled:opacity-60"
            />
          </Labelled>
          <div className="grid gap-2.5 sm:grid-cols-2">
            <Labelled label={S.draftDeadline}>
              <input
                type="datetime-local"
                value={deadline}
                onChange={(e) => setDeadline(e.target.value)}
                disabled={busy}
                className="w-full rounded-md border px-3 py-2 text-sm disabled:opacity-60"
              />
            </Labelled>
            <Labelled label={S.draftPriority}>
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value)}
                disabled={busy}
                className="w-full rounded-md border px-3 py-2 text-sm disabled:opacity-60"
              >
                <option value="high">{S.priorityHigh}</option>
                <option value="medium">{S.priorityMedium}</option>
                <option value="low">{S.priorityLow}</option>
              </select>
            </Labelled>
          </div>
        </div>
      ) : (
        <div className="space-y-1.5">
          <p className="text-sm font-semibold leading-snug">
            {title || <span className="text-muted-foreground">{S.draftTitle}</span>}
          </p>
          {description && (
            <p className="whitespace-pre-wrap text-xs leading-relaxed text-muted-foreground">
              {description}
            </p>
          )}
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
            <span className="inline-flex items-center gap-1">
              <MSIcon name="flag" className="h-3.5 w-3.5" aria-hidden="true" />
              {PRIORITY_LABEL[priority] ?? priority}
            </span>
            {deadline && (
              <span className="inline-flex items-center gap-1">
                <MSIcon name="schedule" className="h-3.5 w-3.5" aria-hidden="true" />
                {new Date(deadline).toLocaleString("uz-UZ", {
                  day: "2-digit",
                  month: "2-digit",
                  year: "numeric",
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </span>
            )}
          </div>
        </div>
      )}

      {/* Ijrochi */}
      <div className="mt-3">
        <div className="mb-1 flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
            {S.executorLabel}
          </span>
          {hasExecutor && (
            <span
              className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                byAi
                  ? "bg-primary/10 text-primary"
                  : "bg-emerald-100 text-emerald-700"
              }`}
            >
              {byAi ? S.executorByAi : S.executorByHuman}
            </span>
          )}
        </div>

        {/* Rahbar aytgan ibora — aniqlanmaganda eng foydali maslahat */}
        {!hasExecutor && task.ai_mention && (
          <p className="mb-1.5 text-[11px] italic text-muted-foreground">
            {S.executorSaid(task.ai_mention)}
          </p>
        )}

        <AssigneePicker
          value={assignees}
          known={known}
          onChange={(ids) => onAssignees(ids)}
        />
      </div>

      {msg && <p className="mt-2 text-xs font-medium text-emerald-700">{msg}</p>}
      {err && <p className="mt-2 text-xs font-medium text-destructive">{err}</p>}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={busy || !hasExecutor || !title.trim()}
          title={!hasExecutor ? S.executorRequired : undefined}
          onClick={() =>
            void run(async () => {
              const group = await routeDraftTask(draftId, task.id, {
                ...body(),
                assignee_ids: assignees,
              });
              onGroupChanged(group);
            }, S.taskRouted)
          }
          className="inline-flex h-9 items-center gap-1.5 rounded-md bg-primary px-3 text-xs font-semibold text-primary-foreground disabled:opacity-50"
        >
          <MSIcon name="send" className="h-4 w-4" aria-hidden="true" />
          {S.route}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            void run(async () => {
              const next = await updateDraftTask(draftId, task.id, body());
              onTaskChanged(next);
              setEditing(false);
            }, S.saved)
          }
          className="inline-flex h-9 items-center gap-1.5 rounded-md border px-3 text-xs font-semibold disabled:opacity-50"
        >
          <MSIcon name="save" className="h-4 w-4" aria-hidden="true" />
          {S.save}
        </button>
        {!hasExecutor && (
          <span className="text-[11px] font-medium text-amber-700">
            {S.executorRequired}
          </span>
        )}
      </div>
    </div>
  );
}

function Labelled({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
        {label}
      </label>
      {children}
    </div>
  );
}
