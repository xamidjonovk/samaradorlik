"use client";

/**
 * Tanlangan kunning majlislari.
 *
 * Bitta qator = vaqt, nom, ishtirokchi soni, fayl belgisi. Qatorni bosish
 * batafsil ko'rinishni ochadi — ma'lumot manbasi ekrandagi tartib bilan bir xil.
 *
 * IKKI GURUH: bo'ladigan majlislar tepada, o'tganlari pastda va so'nib turadi.
 * Kalendardagi yashil belgi bosilganda ro'yxat bo'sh chiqmasligi kerak —
 * ko'rsatkich va ro'yxat bir narsani aytadi. To'liq tarix `Tarix` bo'limida.
 */

import { MSIcon } from "@/components/ui/ms-icon";
import type { MajlisListItem } from "@/lib/majlisApi";
import { formatUzDay, toTashkentTime } from "@/lib/majlisTime";

import { M } from "./strings";

export function MajlisDayList({
  day,
  items,
  loading = false,
  selectedId,
  onSelect,
}: {
  day: string;
  items: MajlisListItem[];
  loading?: boolean;
  selectedId?: string | null;
  onSelect: (id: string) => void;
}) {
  const upcoming = items.filter((m) => !m.closed);
  const closed = items.filter((m) => m.closed);

  return (
    <section className="rounded-[14px] border border-border/60 bg-card p-3.5">
      <h2 className="mb-2.5 text-sm font-bold text-[#343C6A] dark:text-foreground">
        {M.daySelected(formatUzDay(day))}
      </h2>

      {loading && (
        <p className="py-6 text-center text-xs text-muted-foreground">
          {M.loading}
        </p>
      )}

      {!loading && items.length === 0 && (
        <p className="rounded-[10px] bg-muted/60 px-3 py-5 text-center text-xs text-muted-foreground">
          {M.dayEmpty}
        </p>
      )}

      {!loading && upcoming.length > 0 && (
        <>
          {closed.length > 0 && <GroupTitle text={M.dayGroupUpcoming} dot="#D92D20" />}
          <ul className="flex flex-col gap-2">
            {upcoming.map((m) => (
              <Row
                key={m.id}
                item={m}
                selected={selectedId === m.id}
                onSelect={onSelect}
              />
            ))}
          </ul>
        </>
      )}

      {!loading && closed.length > 0 && (
        <>
          <GroupTitle
            text={M.dayGroupClosed}
            dot="#12805C"
            spaced={upcoming.length > 0}
          />
          <ul className="flex flex-col gap-2">
            {closed.map((m) => (
              <Row
                key={m.id}
                item={m}
                selected={selectedId === m.id}
                onSelect={onSelect}
              />
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

function GroupTitle({
  text,
  dot,
  spaced = false,
}: {
  text: string;
  dot: string;
  spaced?: boolean;
}) {
  return (
    <h3
      className={[
        "mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground",
        spaced ? "mt-3.5" : "",
      ].join(" ")}
    >
      <span
        className="h-[7px] w-[7px] rounded-full"
        style={{ backgroundColor: dot }}
        aria-hidden="true"
      />
      {text}
    </h3>
  );
}

function Row({
  item: m,
  selected,
  onSelect,
}: {
  item: MajlisListItem;
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  const cancelled = m.status === "cancelled";
  return (
    <li>
      <button
        type="button"
        onClick={() => onSelect(m.id)}
        aria-current={selected}
        className={[
          "w-full rounded-[10px] border p-3 text-left transition-colors",
          selected
            ? "border-[#343C6A]/60 bg-[#343C6A]/[0.06] dark:border-primary/50 dark:bg-primary/10"
            : "border-border/60 hover:bg-muted/60",
          // O'tgan majlis o'chib turadi, lekin o'qilarli — bosib tafsilotini
          // va fayllarini ochish kerak bo'lib qoladi.
          cancelled || m.closed ? "opacity-60" : "",
        ].join(" ")}
      >
        <div className="flex items-start gap-2.5">
          <span className="mt-[1px] shrink-0 rounded-md bg-[#343C6A]/10 px-2 py-0.5 text-[12px] font-bold tabular-nums text-[#343C6A] dark:bg-primary/20 dark:text-foreground">
            {toTashkentTime(m.starts_at)}
          </span>
          <div className="min-w-0 flex-1">
            <div
              className={[
                "truncate text-[13.5px] font-semibold text-[#343C6A] dark:text-foreground",
                cancelled ? "line-through" : "",
              ].join(" ")}
            >
              {m.title}
            </div>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-muted-foreground">
              <span className="inline-flex items-center gap-1">
                <MSIcon
                  name="group"
                  className="h-[14px] w-[14px]"
                  aria-hidden="true"
                />
                {M.participantsShort(m.participant_count)}
              </span>
              {m.location && (
                <span className="inline-flex min-w-0 items-center gap-1">
                  <MSIcon
                    name={
                      /^https?:\/\//i.test(m.location)
                        ? "videocam"
                        : "location_on"
                    }
                    className="h-[14px] w-[14px] shrink-0"
                    aria-hidden="true"
                  />
                  <span className="truncate max-w-[16rem]">{m.location}</span>
                </span>
              )}
              {m.file_count > 0 && (
                <span className="inline-flex items-center gap-1">
                  <MSIcon
                    name="attach_file"
                    className="h-[14px] w-[14px]"
                    aria-hidden="true"
                  />
                  {M.filesShort(m.file_count)}
                </span>
              )}
              {cancelled ? (
                <span className="rounded-full bg-destructive/12 px-2 py-0.5 font-bold text-destructive">
                  {M.cancelledTag}
                </span>
              ) : (
                m.closed && (
                  <span className="rounded-full bg-[#12805C]/12 px-2 py-0.5 font-bold text-[#0E6B4E] dark:text-emerald-400">
                    {M.finishedTag}
                  </span>
                )
              )}
            </div>
          </div>
        </div>
      </button>
    </li>
  );
}
