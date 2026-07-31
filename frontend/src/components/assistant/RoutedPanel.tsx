"use client";

/**
 * RoutedPanel — `Yo'naltirilgan` tabi.
 *
 * Ijrochiga jo'natilgan topshiriqlar shu yerda SAQLANADI — o'chirilmaydi,
 * yashirilmaydi. Har bir qatorda: topshiriq, kimga ketgani, qachon va kim
 * yo'naltirgani.
 *
 * Ajratish QATOR bo'yicha, karta bo'yicha emas. Uchta topshiriqli murojaatda
 * bittasi yo'naltirilgan bo'lsa, u shu tabda, qolgan ikkitasi esa
 * `Topshiriq tahlili` da turadi. Butun kartani ko'chirish xodim hali qarzdor
 * bo'lgan ishni ko'zdan yashirar edi.
 *
 * Faqat o'qish uchun. Xato yo'naltirishni qaytarish tugmasi ataylab yo'q:
 * yo'naltirilgan qatordan allaqachon haqiqiy `Task` tug'ilgan va uni ijrochi
 * ko'rib turgan bo'lishi mumkin. Uni jimgina bekor qilish topshiriqlar
 * modulidagi holat bilan zid keladi. Kerak bo'lsa alohida so'raysiz.
 */

import { useEffect, useState } from "react";

import { MSIcon } from "@/components/ui/ms-icon";
import { listDraftGroups, type DraftGroup } from "@/lib/assistantApi";

import { DayPicker, dayLabel, dayRange, fromDayKey, toDayKey } from "./DayPicker";
import { OriginalBlock, formatWhen } from "./shared";
import { S } from "./strings";

const DAY_PARAM = "day";

function readDayFromUrl(): Date {
  if (typeof window === "undefined") return new Date();
  const raw = new URLSearchParams(window.location.search).get(DAY_PARAM);
  return (raw && fromDayKey(raw)) || new Date();
}

function writeDayToUrl(day: Date): void {
  if (typeof window === "undefined") return;
  const url = new URL(window.location.href);
  if (toDayKey(day) === toDayKey(new Date())) url.searchParams.delete(DAY_PARAM);
  else url.searchParams.set(DAY_PARAM, toDayKey(day));
  window.history.replaceState(null, "", url.toString());
}

export function RoutedPanel() {
  const [day, setDay] = useState<Date>(() => readDayFromUrl());
  const [groups, setGroups] = useState<DraftGroup[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const { from, to } = dayRange(day);
    void listDraftGroups(from, to, "routed")
      .then((res) => {
        if (cancelled) return;
        setGroups(res.items);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Yuklab bo'lmadi");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [day]);

  const total = groups.reduce((n, g) => n + g.tasks.length, 0);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <DayPicker
          day={day}
          onChange={(next) => {
            setDay(next);
            writeDayToUrl(next);
          }}
        />
        <span className="text-sm text-muted-foreground">
          {loading ? S.dayLoading : `${dayLabel(day)} · ${total}`}
        </span>
        <span className="ml-auto text-[11px] text-muted-foreground">{S.routedReadOnly}</span>
      </div>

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
            name="outbox"
            className="mx-auto h-8 w-8 text-muted-foreground"
            aria-hidden="true"
          />
          <p className="mt-3 text-sm font-medium">{S.routedEmpty}</p>
          <p className="mt-1 text-xs text-muted-foreground">{S.routedEmptyHint}</p>
        </div>
      )}

      {groups.map((g) => (
        <div key={g.draft_id} className="rounded-lg border bg-card p-4 space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-sm font-semibold">
                {g.submission?.creator_name || "Murojaat"}
              </p>
              <p className="mt-0.5 text-[11px] text-muted-foreground">
                {formatWhen(g.created_at)} · {S.groupTaskCount(g.tasks.length)}
              </p>
            </div>
            {g.pending_count > 0 && (
              <span className="shrink-0 rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-semibold text-amber-800">
                {S.routedStillPending(g.pending_count)}
              </span>
            )}
          </div>

          {/* Asl murojaat — bu tabda ham ko'rinadi, u submissionga tegishli. */}
          <OriginalBlock submission={g.submission} />

          <div className="space-y-2.5">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
              {S.tabRouted}
            </p>
            {g.tasks.map((t, i) => (
              <div
                key={t.id}
                className="rounded-lg border border-emerald-300 bg-emerald-50/40 p-3"
              >
                <div className="flex items-start gap-2">
                  <span className="mt-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-emerald-100 px-1.5 text-[11px] font-semibold text-emerald-700">
                    {i + 1}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold leading-snug">
                      {t.title || "—"}
                    </p>
                    {t.description && (
                      <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-muted-foreground">
                        {t.description}
                      </p>
                    )}
                  </div>
                  <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                    <MSIcon name="task_alt" className="h-3.5 w-3.5" aria-hidden="true" />
                    {S.taskAlreadyRouted}
                  </span>
                </div>

                <dl className="mt-3 grid gap-x-4 gap-y-1.5 text-[11px] sm:grid-cols-2">
                  <Row
                    icon="group"
                    label={S.routedExecutor}
                    value={t.assignees.map((a) => a.full_name).join(", ") || "—"}
                  />
                  <Row
                    icon="schedule"
                    label={S.routedWhen}
                    value={t.routed_at ? formatWhen(t.routed_at) : "—"}
                  />
                  <Row
                    icon="person"
                    label={S.routedByWhom}
                    value={t.routed_by_name || "—"}
                  />
                  <Row
                    icon="task"
                    label={S.routedTaskLink}
                    value={t.routed_task_id ? t.routed_task_id.slice(0, 8) : "—"}
                  />
                </dl>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function Row({
  icon,
  label,
  value,
}: {
  icon: string;
  label: string;
  value: string;
}) {
  return (
    <div className="flex items-start gap-1.5">
      <MSIcon
        name={icon}
        className="mt-[1px] h-3.5 w-3.5 shrink-0 text-muted-foreground"
        aria-hidden="true"
      />
      <dt className="shrink-0 font-semibold text-muted-foreground">{label}:</dt>
      <dd className="min-w-0 flex-1 break-words">{value}</dd>
    </div>
  );
}
