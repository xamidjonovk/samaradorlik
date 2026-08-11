"use client";

/**
 * DraftPanel — "Topshiriq tahlili" tabi, kun bo'yicha.
 *
 * Ochilganda BUGUNGI murojaatlar ko'rinadi, bironta bosishsiz. Boshqa kunga
 * o'tish `DayPicker` orqali. Tanlangan kun URL da (`?day=`) turadi, shuning
 * uchun sahifa yangilansa ham yo'qolmaydi.
 *
 * Bitta murojaat bir nechta topshiriq berishi mumkin. Shu sababli kartaning
 * tuzilishi:
 *
 *     ┌ ASL MUROJAAT  (bir marta, guruh boshida — u submissionga tegishli)
 *     ├ 1-topshiriq   (mustaqil tahrir / o'chirish / yo'naltirish)
 *     ├ 2-topshiriq
 *     └ Hammasini yo'naltirish
 *
 * Asl murojaat hech qachon o'zgartirilmaydi va o'chirilmaydi — u audit izi.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { MSIcon } from "@/components/ui/ms-icon";
import {
  createDraftTask,
  failDraft,
  listDraftGroups,
  retryDraft,
  routeAllDraftTasks,
  type DraftGroup,
  type DraftTask,
} from "@/lib/assistantApi";

import { DayPicker, dayLabel, dayRange, fromDayKey, toDayKey } from "./DayPicker";
import { DraftTaskRow } from "./DraftTaskRow";
import { useAdjustPendingCount } from "./PendingBadge";
import { wsClient } from "@/lib/ws";
import { OriginalBlock, StateBadge, formatWhen } from "./shared";
import { S } from "./strings";

const DAY_PARAM = "day";

/** URL dagi kun — sahifa yangilansa ham saqlanadi, havola qilib yuborsa ham. */
function readDayFromUrl(): Date {
  if (typeof window === "undefined") return new Date();
  const raw = new URLSearchParams(window.location.search).get(DAY_PARAM);
  return (raw && fromDayKey(raw)) || new Date();
}

function writeDayToUrl(day: Date): void {
  if (typeof window === "undefined") return;
  const url = new URL(window.location.href);
  const today = toDayKey(new Date());
  const key = toDayKey(day);
  if (key === today) url.searchParams.delete(DAY_PARAM);
  else url.searchParams.set(DAY_PARAM, key);
  // `replaceState` — Next marshrutini qayta yuklamaydi, orqaga tugmasini
  // ham keraksiz yozuvlar bilan to'ldirmaydi.
  window.history.replaceState(null, "", url.toString());
}

export function DraftPanel() {
  const [day, setDay] = useState<Date>(() => readDayFromUrl());
  const [groups, setGroups] = useState<DraftGroup[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [truncated, setTruncated] = useState(false);

  const adjustPending = useAdjustPendingCount();

  const changeDay = useCallback((next: Date) => {
    setDay(next);
    writeDayToUrl(next);
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const { from, to } = dayRange(day);
    void listDraftGroups(from, to, "pending")
      .then((res) => {
        if (cancelled) return;
        setGroups(res.items);
        setTruncated(res.truncated);
        setError(null);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Yuklab bo'lmadi");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [day]);

  // Background STT/AI tugaganda ochiq panel o'zi yangilanadi. Faqat
  // ANALYZING kartalar almashtiriladi — boshqa kartadagi saqlanmagan qo'lda
  // tahrirni polling ustiga yozmaydi. WS tez yo'l, 3s polling kafolat.
  const hasAnalyzing = groups.some((group) => group.state === "analyzing");
  useEffect(() => {
    if (!hasAnalyzing) return;
    let cancelled = false;
    const refreshAnalyzing = () => {
      const { from, to } = dayRange(day);
      void listDraftGroups(from, to, "pending").then((res) => {
        if (cancelled) return;
        const fresh = new Map(res.items.map((group) => [group.draft_id, group]));
        setGroups((current) =>
          current.map((group) =>
            group.state === "analyzing" ? fresh.get(group.draft_id) ?? group : group,
          ),
        );
      });
    };
    const off = wsClient.on("assistant.draft.created", refreshAnalyzing);
    const timer = window.setInterval(refreshAnalyzing, 3_000);
    return () => {
      cancelled = true;
      off();
      window.clearInterval(timer);
    };
  }, [day, hasAnalyzing]);

  // Saqlanmagan tahrir bilan sahifadan chiqilsa ogohlantiramiz. Guruhlar
  // o'z holatini `dirtyRef` orqali bildiradi.
  const dirtyRef = useRef<Set<string>>(new Set());
  useEffect(() => {
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      if (dirtyRef.current.size === 0) return;
      e.preventDefault();
      e.returnValue = "";
      return "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, []);

  const replaceGroup = useCallback((next: DraftGroup) => {
    setGroups((prev) => prev.map((g) => (g.draft_id === next.draft_id ? next : g)));
  }, []);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <DayPicker day={day} onChange={changeDay} />
        <span className="text-sm text-muted-foreground">
          {loading ? S.dayLoading : `${dayLabel(day)} · ${groups.length}`}
        </span>
      </div>

      {truncated && (
        <p className="rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          {S.dayTruncated(groups.length)}
        </p>
      )}

      {error && (
        <div
          className="rounded-lg border border-destructive/30 bg-destructive/5 p-4 text-sm text-destructive"
          role="alert"
        >
          {error}
        </div>
      )}

      {!loading && !error && groups.length === 0 && (
        <div className="rounded-lg border p-10 text-center">
          <MSIcon
            name="event_available"
            className="mx-auto h-8 w-8 text-muted-foreground"
            aria-hidden="true"
          />
          <p className="mt-3 text-sm font-medium">{S.dayEmpty}</p>
          <p className="mt-1 text-xs text-muted-foreground">{S.dayEmptyHint}</p>
        </div>
      )}

      {groups.map((g) => (
        <GroupCard
          key={g.draft_id}
          group={g}
          onChanged={replaceGroup}
          onRouted={(n) => adjustPending(-n)}
          onDirtyChange={(id, dirty) => {
            if (dirty) dirtyRef.current.add(id);
            else dirtyRef.current.delete(id);
          }}
        />
      ))}
    </div>
  );
}

function GroupCard({
  group,
  onChanged,
  onRouted,
  onDirtyChange,
}: {
  group: DraftGroup;
  onChanged: (g: DraftGroup) => void;
  onRouted: (routedCount: number) => void;
  onDirtyChange: (taskId: string, dirty: boolean) => void;
}) {
  // Ijrochi tanlovi guruh darajasida turadi: "Hammasini yo'naltirish" har bir
  // qatorda nima tanlanganini bilishi kerak.
  const [picks, setPicks] = useState<Record<string, string[]>>(() =>
    Object.fromEntries(group.tasks.map((t) => [t.id, t.assignee_ids ?? []])),
  );
  // Qatorlarning saqlanmagan tahrirlari. "Hammasini yo'naltirish" ularni ham
  // yuboradi — ilgari faqat ijrochi ketardi va tuzatishlar jimgina yo'qolardi.
  const [edits, setEdits] = useState<
    Record<string, { title: string; description: string; priority: string; deadline: string; dirty: boolean }>
  >({});
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [newTitle, setNewTitle] = useState("");

  useEffect(() => {
    setPicks((prev) => {
      const next: Record<string, string[]> = {};
      for (const t of group.tasks) next[t.id] = prev[t.id] ?? t.assignee_ids ?? [];
      return next;
    });
  }, [group.tasks]);

  const pending = useMemo(
    () => group.tasks.filter((t) => t.state === "editing"),
    [group.tasks],
  );

  const replaceTask = useCallback(
    (next: DraftTask) => {
      onChanged({
        ...group,
        tasks: group.tasks.map((t) => (t.id === next.id ? next : t)),
      });
    },
    [group, onChanged],
  );

  const handleGroupChanged = useCallback(
    (next: DraftGroup, routedDelta: number) => {
      onChanged(next);
      if (routedDelta) onRouted(routedDelta);
    },
    [onChanged, onRouted],
  );

  const routeAll = useCallback(async () => {
    const items = pending
      .filter((t) => (picks[t.id] ?? []).length > 0 && (t.title || "").trim())
      .map((t) => {
        const e = edits[t.id];
        return {
          task_id: t.id,
          version: t.version,
          assignee_ids: picks[t.id] ?? [],
          // SAQLAB-KEYIN-YUBORISH: joriy tahrirlar birga ketadi.
          title: e ? e.title.trim() || null : undefined,
          description: e ? e.description.trim() || null : undefined,
          priority: e ? e.priority : undefined,
          // `undefined` EMAS, `null`: bo'shatilgan muddat serverga "tozala"
          // deb yetib borishi kerak. `undefined` JSON dan tushib qolardi va
          // server eski muddatni saqlab qolardi.
          deadline: e ? (e.deadline ? new Date(e.deadline).toISOString() : null) : undefined,
        };
      });
    if (items.length === 0) {
      setErr(S.routeAllHint);
      return;
    }
    setBusy(true);
    setErr(null);
    setNote(null);
    try {
      const results = await routeAllDraftTasks(group.draft_id, items);
      const ok = results.filter((r) => r.ok).length;
      const fail = results.length - ok;
      setNote(fail ? S.routeAllPartial(ok, fail) : S.taskRouted);
      if (ok) onRouted(ok);
      // Server holatini qayta o'qish: qaysi qator o'tgani aniq ko'rinsin.
      const first = results.find((r) => !r.ok);
      if (first?.error) setErr(first.error);
      // Server holatini qayta o'qish: qaysi qator o'tgani aniq ko'rinsin.
      const { from, to } = dayRange(new Date(group.created_at));
      const fresh = await listDraftGroups(from, to, "pending");
      const mine = fresh.items.find((g) => g.draft_id === group.draft_id);
      if (mine) onChanged(mine);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Xatolik");
    } finally {
      setBusy(false);
    }
  }, [pending, picks, edits, group, onChanged, onRouted]);

  return (
    <div className="rounded-lg border bg-card p-4 space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-semibold">
            {group.submission?.creator_name || "Murojaat"}
          </p>
          <p className="mt-0.5 text-[11px] text-muted-foreground">
            {formatWhen(group.created_at)}
            {group.tasks.length > 0 ? ` · ${S.groupTaskCount(group.tasks.length)}` : ""}
          </p>
        </div>
        <StateBadge state={group.state} />
      </div>

      {group.state === "failed" && group.error_message && (
        <div className="rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-xs text-destructive">
          {group.error_message}
        </div>
      )}

      {/* Asl murojaat — guruh boshida, BIR MARTA. */}
      <OriginalBlock submission={group.submission} />

      {group.state === "analyzing" && group.tasks.length === 0 ? (
        <div className="flex items-center gap-3 rounded-lg border border-dashed px-4 py-5 text-sm text-muted-foreground">
          <span className="h-5 w-5 animate-spin rounded-full border-2 border-primary border-t-transparent" />
          Ovoz va fayllar backgroundda tahlil qilinmoqda…
        </div>
      ) : group.tasks.length > 0 ? (
        <div className="space-y-3">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
            {S.groupTasks}
          </p>
          {group.tasks.map((t, i) => (
            <DraftTaskRow
              key={t.id}
              draftId={group.draft_id}
              task={t}
              index={i}
                  assignees={picks[t.id] ?? []}
              onAssignees={(ids) => setPicks((p) => ({ ...p, [t.id]: ids }))}
              onEdits={(e) => {
                // Qiymat chindan o'zgarmagan bo'lsa AYNAN o'sha obyektni
                // qaytaramiz — React holatni o'zgarmagan deb biladi va
                // qayta render qilmaydi. Har safar yangi obyekt qaytarish
                // keraksiz render zanjirini boshlab yuborardi.
                setEdits((prev) => {
                  const old = prev[t.id];
                  if (
                    old &&
                    old.title === e.title &&
                    old.description === e.description &&
                    old.priority === e.priority &&
                    old.deadline === e.deadline &&
                    old.dirty === e.dirty
                  ) {
                    return prev;
                  }
                  return { ...prev, [t.id]: e };
                });
                onDirtyChange(t.id, e.dirty);
              }}
              onTaskChanged={replaceTask}
              onGroupChanged={(g) => handleGroupChanged(g, 1)}
            />
          ))}
        </div>
      ) : (
        <NoTasksBlock
          group={group}
          allDeleted={group.all_deleted}
          adding={adding}
          busy={busy}
          onAdding={setAdding}
          onError={setErr}
          onBusy={setBusy}
          onChanged={onChanged}
        />
      )}

      {note && <p className="text-xs font-medium text-emerald-700">{note}</p>}
      {err && <p className="text-xs font-medium text-destructive">{err}</p>}

      <div className="flex flex-wrap gap-2">
        {pending.length > 1 && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void routeAll()}
            className="inline-flex h-9 items-center gap-1.5 rounded-md bg-primary px-3 text-xs font-semibold text-primary-foreground disabled:opacity-50"
          >
            <MSIcon name="send" className="h-4 w-4" aria-hidden="true" />
            {S.routeAll}
          </button>
        )}
        {group.tasks.length > 0 && (
          <button
            type="button"
            disabled={busy}
            onClick={() => setAdding(true)}
            className="inline-flex h-9 items-center gap-1.5 rounded-md border px-3 text-xs font-semibold disabled:opacity-50"
          >
            <MSIcon name="add" className="h-4 w-4" aria-hidden="true" />
            {S.noTasksAddManual}
          </button>
        )}
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            const reason = window.prompt(S.failNotePrompt);
            if (!reason || reason.trim().length < 3) return;
            setBusy(true);
            setErr(null);
            void failDraft(group.draft_id, {
              version: group.version,
              note: reason.trim(),
            })
              .then((d) => onChanged({ ...group, state: d.state, error_message: d.error_message, version: d.version }))
              .catch((e) => setErr(e instanceof Error ? e.message : "Xatolik"))
              .finally(() => setBusy(false));
          }}
          className="inline-flex h-9 items-center gap-1.5 rounded-md border border-destructive/40 px-3 text-xs font-semibold text-destructive disabled:opacity-50"
        >
          <MSIcon name="report" className="h-4 w-4" aria-hidden="true" />
          {S.sendToError}
        </button>
      </div>

      {adding && (
        <ManualTaskForm
          busy={busy}
          title={newTitle}
          onTitle={setNewTitle}
          onCancel={() => {
            setAdding(false);
            setNewTitle("");
          }}
          onSubmit={() => {
            const t = newTitle.trim();
            if (!t) return;
            setBusy(true);
            setErr(null);
            void createDraftTask(group.draft_id, { title: t, priority: "medium" })
              .then((row) => {
                onChanged({ ...group, tasks: [...group.tasks, row], no_tasks: false });
                setAdding(false);
                setNewTitle("");
              })
              .catch((e) => setErr(e instanceof Error ? e.message : "Xatolik"))
              .finally(() => setBusy(false));
          }}
        />
      )}
    </div>
  );
}

/**
 * §10 — tahlil birorta topshiriq topmagan holat.
 *
 * AI ning "topshiriq aniqlanmadi" izohi topshiriq sarlavhasi sifatida
 * YOZILMAYDI. Buning o'rniga tinch bo'sh holat: asl murojaat yuqorida
 * turibdi, bu yerda oddiy o'zbekcha izoh va ikkita amal.
 */
function NoTasksBlock({
  group,
  allDeleted,
  adding,
  busy,
  onAdding,
  onError,
  onBusy,
  onChanged,
}: {
  group: DraftGroup;
  allDeleted: boolean;
  adding: boolean;
  busy: boolean;
  onAdding: (v: boolean) => void;
  onError: (v: string | null) => void;
  onBusy: (v: boolean) => void;
  onChanged: (g: DraftGroup) => void;
}) {
  return (
    <div className="rounded-lg border border-dashed p-5 text-center">
      <MSIcon
        name={allDeleted ? "delete_sweep" : "search_off"}
        className="mx-auto h-7 w-7 text-muted-foreground"
        aria-hidden="true"
      />
      <p className="mt-2 text-sm font-semibold">
        {allDeleted ? S.allDeletedTitle : S.noTasksTitle}
      </p>
      <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-muted-foreground">
        {allDeleted ? S.allDeletedBody : S.noTasksBody}
      </p>
      <div className="mt-3 flex flex-wrap justify-center gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            onBusy(true);
            onError(null);
            void retryDraft(group.draft_id)
              .then(() =>
                onChanged({ ...group, state: "analyzing", no_tasks: false }),
              )
              .catch((e) => onError(e instanceof Error ? e.message : "Xatolik"))
              .finally(() => onBusy(false));
          }}
          className="inline-flex h-9 items-center gap-1.5 rounded-md border px-3 text-xs font-semibold disabled:opacity-50"
        >
          <MSIcon name="restart_alt" className="h-4 w-4" aria-hidden="true" />
          {S.retryAnalysis}
        </button>
        {!adding && (
          <button
            type="button"
            disabled={busy}
            onClick={() => onAdding(true)}
            className="inline-flex h-9 items-center gap-1.5 rounded-md bg-primary px-3 text-xs font-semibold text-primary-foreground disabled:opacity-50"
          >
            <MSIcon name="add" className="h-4 w-4" aria-hidden="true" />
            {S.noTasksAddManual}
          </button>
        )}
      </div>
      {/* Qo'lda qo'shish formasi kartaning pastida chiziladi — bu blok
          faqat bo'sh holatni va ikkita amalni ko'rsatadi. */}
    </div>
  );
}

function ManualTaskForm({
  busy,
  title,
  onTitle,
  onCancel,
  onSubmit,
}: {
  busy: boolean;
  title: string;
  onTitle: (v: string) => void;
  onCancel: () => void;
  onSubmit: () => void;
}) {
  return (
    <div className="rounded-md border p-3">
      <label className="mb-1 block text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
        {S.manualTitle}
      </label>
      <input
        value={title}
        autoFocus
        onChange={(e) => onTitle(e.target.value)}
        placeholder={S.manualTitlePlaceholder}
        className="w-full rounded-md border px-3 py-2 text-sm"
      />
      <div className="mt-2 flex gap-2">
        <button
          type="button"
          disabled={busy || !title.trim()}
          onClick={onSubmit}
          className="inline-flex h-8 items-center rounded-md bg-primary px-3 text-xs font-semibold text-primary-foreground disabled:opacity-50"
        >
          {S.manualSave}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="inline-flex h-8 items-center rounded-md border px-3 text-xs font-semibold"
        >
          {S.manualCancel}
        </button>
      </div>
    </div>
  );
}
