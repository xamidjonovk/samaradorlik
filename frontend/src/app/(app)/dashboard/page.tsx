"use client";
import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { useQuery } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { tasksApi, usersApi, departmentsApi } from "@hokimiyat/shared/api";
import { useAuthStore } from "@/store/authStore";
import { useHasPermission } from "@/hooks/use-permissions";
import { VoiceTaskButton } from "@/components/tasks/VoiceTaskButton";
import { TaskInsightVoiceButton } from "@/components/tasks/TaskInsightVoiceButton";
import { LazyDashboardSection } from "@/components/dashboard/LazyDashboardSection";

// ECharts-backed map → browser only, lazy so it never weighs down the dashboard
// for users without the widget permission.
const RegionMapWidget = dynamic(
  () => import("@/components/region/RegionMapWidget"),
  { ssr: false, loading: () => <Skeleton className="h-[460px]" /> },
);
// Narx ticker → browser only, lazy so it never weighs down the dashboard
// for users without the widget permission.
const PriceTickerWidget = dynamic(
  () => import("@/components/region/PriceTickerWidget"),
  { ssr: false, loading: () => <Skeleton className="h-10 flex-1 min-w-0" /> },
);
// Staff monitoring → lazy, so the summary request and its chunk never load for
// the (default-deny) majority without the staff:view grant.
const StaffMonitorWidget = dynamic(
  () => import("@/components/staff/StaffMonitorWidget"),
  { ssr: false, loading: () => <Skeleton className="h-[420px] rounded-[20px]" /> },
);
// Approved LLM summaries from "Dashboardga fayllar" — lazy: it costs its own
// request and the glass surface is browser-only anyway. Skeleton height matches
// the loaded block so the page does not jump (CLS).
const SummaryTickets = dynamic(
  () =>
    import("@/components/dashboard-files/SummaryTickets").then(
      (m) => m.SummaryTickets,
    ),
  { ssr: false, loading: () => <Skeleton className="h-[260px] rounded-[24px]" /> },
);
// Per-source rollup table — sits under the reports section. Lazy for the same
// reason: it is below the fold and costs its own aggregate request.
const TaskSourceStatsTable = dynamic(
  () =>
    import("@/components/dashboard/TaskSourceStatsTable").then(
      (m) => m.TaskSourceStatsTable,
    ),
  { ssr: false, loading: () => <Skeleton className="h-64 rounded-[20px]" /> },
);
import type {
  Task,
  TaskFlagType,
  LeaderboardEntry,
  Department,
} from "@hokimiyat/shared/types";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { FLAG_LABEL } from "@/lib/taskStatus";

// ── D2b design tokens (BankDash direction) ──────────────────────────────
// Reused across the redesigned dashboard so the palette stays in one place.
// Rendered against semantic Tailwind tokens where possible so the app's
// dark-mode class carries through (darkMode:"class").
const CARD =
  "bg-card rounded-[20px] shadow-[0_12px_32px_-20px_rgba(20,24,60,.28)] border border-border/40";

function initials(name?: string) {
  if (!name) return "—";
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
}

// ── Attention column (Shoshilinch / Kechikkan / Bloklangan) ─────────────
function AttentionColumn({
  dot,
  title,
  count,
  countClass,
  children,
}: {
  dot: string;
  title: string;
  count: number;
  countClass: string;
  children: ReactNode;
}) {
  return (
    <Card className={cn(CARD, "flex-1 min-w-0")}>
      <CardContent className="p-5">
        <div className="flex items-center gap-2 mb-3.5">
          <span
            className="w-2.5 h-2.5 rounded-full"
            style={{ background: dot }}
          />
          <span className="text-[15px] font-bold text-[#343C6A] dark:text-foreground">
            {title}
          </span>
          <span
            className={cn(
              "ml-auto text-[11px] font-bold px-2 py-0.5 rounded-full",
              countClass,
            )}
          >
            {count}
          </span>
        </div>
        <div className="flex flex-col gap-2.5">{children}</div>
      </CardContent>
    </Card>
  );
}

function AttentionEmpty() {
  return (
    <p className="text-xs text-muted-foreground text-center py-6">
      Hozircha yo'q
    </p>
  );
}

/**
 * «Kim berdi → kimga» ikki qatorda.
 *
 * Ilgari kartada faqat ijrochi bor edi — topshiriqni kim yuborgani ekranning
 * hech qayerida ko'rinmasdi.
 */
function TaskPeople({ task }: { task: Task }) {
  const assignees = task.assignees.map((a) => a.full_name).join(", ");
  return (
    <div className="min-w-0 text-[11px] leading-tight text-muted-foreground">
      <p className="truncate">
        <span className="font-medium text-foreground/80">Yaratdi:</span>{" "}
        {task.creator_name ?? "—"}
      </p>
      <p className="truncate">
        <span className="font-medium text-foreground/80">Ijrochi:</span>{" "}
        {assignees || "—"}
      </p>
    </div>
  );
}

export default function DashboardPage() {
  const user = useAuthStore((s) => s.user);
  const canRegionMap = useHasPermission("dashboard:region_map");
  const canPriceTicker = useHasPermission("dashboard:price_ticker");
  // report:view gates the org-wide performance leaderboard, matching the
  // permission-based widget pattern already used for the region widgets.
  const canLeaderboard = useHasPermission("report:view");
  // staff:view is default-deny (seeded with no role_permissions rows), so the
  // widget stays hidden until an admin grants it per user.
  const canStaffMonitor = useHasPermission("staff:view");
  const [secondaryReady, setSecondaryReady] = useState(false);

  // Birinchi ekran va hisobot kategoriyalariga yo'l beramiz; pastdagi reyting
  // so'rovlari browser bo'shagach boshlanadi.
  useEffect(() => {
    const win = window as Window & {
      requestIdleCallback?: (cb: () => void, options?: { timeout: number }) => number;
      cancelIdleCallback?: (id: number) => void;
    };
    if (win.requestIdleCallback) {
      const id = win.requestIdleCallback(() => setSecondaryReady(true), { timeout: 1_500 });
      return () => win.cancelIdleCallback?.(id);
    }
    const id = window.setTimeout(() => setSecondaryReady(true), 800);
    return () => window.clearTimeout(id);
  }, []);

  const { data, isLoading } = useQuery({
    queryKey: ["tasks", "all"],
    queryFn: () =>
      tasksApi.list({ page_size: 200 }).then((r) => r.data.items as Task[]),
  });

  const { data: leaderboard } = useQuery({
    queryKey: ["users", "leaderboard"],
    queryFn: () =>
      usersApi.leaderboard({ limit: 5 }).then((r) => r.data as LeaderboardEntry[]),
    enabled: canLeaderboard && secondaryReady,
  });

  const { data: departments } = useQuery({
    queryKey: ["departments", "all"],
    queryFn: () => departmentsApi.list().then((r) => r.data as Department[]),
    enabled: canLeaderboard && secondaryReady,
  });

  const tasks: Task[] = data ?? [];

  // TASK_FLOW.md §2.1: terminal statuses are excluded from "active" rollups.
  const TERMINAL = new Set(["completed", "cancelled", "archived"]);
  const hasFlag = (t: Task, f: TaskFlagType) =>
    (t.active_flags ?? []).includes(f);

  const total = tasks.length;
  const completed = tasks.filter((t) => t.status === "completed").length;
  const delayed = tasks.filter(
    (t) => !TERMINAL.has(t.status) && hasFlag(t, "delayed"),
  ).length;
  const blockedFlag = tasks.filter(
    (t) => !TERMINAL.has(t.status) && hasFlag(t, "blocked"),
  ).length;
  const escalated = tasks.filter(
    (t) => !TERMINAL.has(t.status) && hasFlag(t, "escalated"),
  ).length;

  // Active = everything not in a terminal state (mirrors the hero "Jami faol").
  const activeTotal = tasks.filter((t) => !TERMINAL.has(t.status)).length;
  const completionRate = total > 0 ? Math.round((completed / total) * 100) : 0;

  // Shoshilinch: non-terminal tasks whose deadline is within the next 24h.
  const urgentTasks = tasks
    .filter((t) => {
      if (!t.deadline || TERMINAL.has(t.status)) return false;
      const ms = new Date(t.deadline).getTime() - Date.now();
      return ms > 0 && ms < 24 * 60 * 60 * 1000;
    })
    .sort(
      (a, b) =>
        new Date(a.deadline!).getTime() - new Date(b.deadline!).getTime(),
    )
    .slice(0, 4);

  // Kechikkan list = active DELAYED flag, worst offenders first.
  const delayedList = tasks
    .filter((t) => !TERMINAL.has(t.status) && hasFlag(t, "delayed"))
    .sort(
      (a, b) =>
        new Date(a.deadline ?? 0).getTime() -
        new Date(b.deadline ?? 0).getTime(),
    )
    .slice(0, 4);

  // Bloklangan list = active BLOCKED flag.
  const blockedList = tasks
    .filter((t) => !TERMINAL.has(t.status) && hasFlag(t, "blocked"))
    .slice(0, 4);

  // Eskalatsiya list (kept from the previous dashboard so nothing is lost).
  const escalatedList = tasks
    .filter((t) => !TERMINAL.has(t.status) && hasFlag(t, "escalated"))
    .slice(0, 5);

  const deptName = (id?: string) =>
    departments?.find((d) => d.id === id)?.name ?? "";

  // Hardcoded uz-Latn names so the hero band stays Uzbek regardless of the
  // runtime's ICU locale data (uz-UZ can fall back to English in some builds).
  const UZ_WEEKDAYS = [
    "Yakshanba",
    "Dushanba",
    "Seshanba",
    "Chorshanba",
    "Payshanba",
    "Juma",
    "Shanba",
  ];
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  const heroDate = `${UZ_WEEKDAYS[now.getDay()]} · ${pad(now.getDate())}.${pad(
    now.getMonth() + 1,
  )}.${now.getFullYear()}`;

  const fmtCountdown = (deadline: string) => {
    const ms = new Date(deadline).getTime() - Date.now();
    const h = Math.max(0, Math.floor(ms / 3_600_000));
    const m = Math.max(0, Math.floor((ms % 3_600_000) / 60_000));
    return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
  };

  const daysLate = (deadline?: string) => {
    if (!deadline) return "—";
    const d = Math.floor(
      (Date.now() - new Date(deadline).getTime()) / 86_400_000,
    );
    return d > 0 ? `${d} kun` : "bugun";
  };

  if (isLoading) {
    return (
      <div className="p-4 sm:p-6 space-y-6">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-40 rounded-[22px]" />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-56" />
          ))}
        </div>
        <Skeleton className="h-64" />
      </div>
    );
  }

  return (
    <div className="max-w-full overflow-hidden p-4 sm:p-6 space-y-4 sm:space-y-6">
      <div className="flex min-w-0 flex-col gap-3 lg:flex-row lg:items-center lg:gap-4">
        <div className="flex min-w-0 items-start gap-2 sm:items-center sm:gap-3">
          <div className="min-w-0 flex-1">
            <h1 className="text-xl sm:text-2xl font-bold">Boshqaruv paneli</h1>
            <p className="mt-1 break-words text-sm text-muted-foreground">
              Diqqat markazi ko'rinishi ·{" "}
              <span className="font-medium text-foreground">
                {user?.full_name}
              </span>
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <VoiceTaskButton />
            <TaskInsightVoiceButton />
          </div>
        </div>
        {canPriceTicker && <PriceTickerWidget className="min-w-0 flex-1" />}
      </div>

      {/* ── D2b hero band ─────────────────────────────────────────────── */}
      <div className="relative flex flex-col justify-between gap-6 overflow-hidden rounded-[22px] bg-[radial-gradient(130%_130%_at_85%_0%,#1E5590_0%,#154273_45%,#0D2E51_100%)] px-5 py-6 sm:px-8 sm:py-7 lg:flex-row lg:items-center">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src="/Hokimiyat.svg"
          alt=""
          aria-hidden="true"
          className="pointer-events-none absolute select-none opacity-[0.08]"
          style={{
            width: 500,
            height: 500,
            top: -120,
            right: 80,
            filter: "brightness(0) invert(1)",
          }}
        />
        <div className="relative">
          <div className="text-white/70 text-sm font-semibold capitalize">
            {heroDate}
          </div>
          <div className="text-white text-2xl sm:text-3xl font-extrabold tracking-tight mt-1.5 mb-4">
            {urgentTasks.length > 0
              ? `Bugun ${urgentTasks.length} ta vazifa diqqat talab qiladi`
              : "Bugun shoshilinch vazifa yo'q"}
          </div>
          <div className="flex flex-wrap gap-3">
            <HeroPill
              value={activeTotal}
              label="Jami faol"
              valueClass="text-white"
            />
            <HeroPill
              value={`${completionRate}%`}
              label="Bajarilish"
              valueClass="text-[#8CF5C0]"
            />
            <HeroPill
              value={delayed}
              label="Kechikkan"
              valueClass="text-[#FFC97A]"
            />
            <HeroPill
              value={escalated}
              label="Eskalatsiya"
              valueClass="text-[#FF8FD6]"
            />
          </div>
        </div>
        {/* completion donut ring */}
        <div
          className="relative shrink-0 self-start lg:self-center"
          style={{
            width: 132,
            height: 132,
            borderRadius: "50%",
            background: `conic-gradient(#8CF5C0 0 ${completionRate}%, rgba(255,255,255,.16) ${completionRate}% 100%)`,
          }}
        >
          <div className="absolute inset-[17px] rounded-full bg-[#0D2E51] flex flex-col items-center justify-center">
            <div className="text-white text-2xl font-extrabold tracking-tight">
              {completionRate}%
            </div>
            <div className="text-white/55 text-[10px]">bajarildi</div>
          </div>
        </div>
      </div>

      {/* Approved "Dashboardga fayllar" summaries, grouped into category
          tiles. Sits above the attention columns: the reports are the thing
          leaders open the dashboard for, and below the fold they were missed. */}
      <SummaryTickets />

      {/* ── D2b attention columns ─────────────────────────────────────── */}
      <div className="flex flex-col lg:flex-row gap-4 sm:gap-5">
        <AttentionColumn
          dot="#BE123C"
          title="Shoshilinch"
          count={urgentTasks.length}
          countClass="text-[#BE123C] bg-[#FFE4E6] dark:bg-[#BE123C]/20"
        >
          {urgentTasks.length === 0 ? (
            <AttentionEmpty />
          ) : (
            urgentTasks.map((t) => (
              <div
                key={t.id}
                className="rounded-[10px] border border-border/60 border-l-4 border-l-[#BE123C] p-3"
              >
                <div className="text-[13.5px] font-semibold text-[#343C6A] dark:text-foreground truncate">
                  {t.title}
                </div>
                <div className="flex justify-between gap-2 mt-2">
                  <TaskPeople task={t} />
                  <span className="shrink-0 font-mono text-[11px] font-bold text-[#BE123C]">
                    {fmtCountdown(t.deadline!)}
                  </span>
                </div>
              </div>
            ))
          )}
        </AttentionColumn>

        <AttentionColumn
          dot="#D97706"
          title="Kechikkan"
          count={delayed}
          countClass="text-[#D97706] bg-[#FEF3C7] dark:bg-[#D97706]/20"
        >
          {delayedList.length === 0 ? (
            <AttentionEmpty />
          ) : (
            delayedList.map((t) => (
              <div
                key={t.id}
                className="rounded-[10px] border border-border/60 border-l-4 border-l-[#D97706] p-3"
              >
                <div className="text-[13.5px] font-semibold text-[#343C6A] dark:text-foreground truncate">
                  {t.title}
                </div>
                <div className="flex justify-between gap-2 mt-2">
                  <TaskPeople task={t} />
                  <span className="shrink-0 text-[11px] font-bold text-[#D97706]">
                    {daysLate(t.deadline)}
                  </span>
                </div>
              </div>
            ))
          )}
        </AttentionColumn>

        <AttentionColumn
          dot="#8B5CF6"
          title="Bloklangan"
          count={blockedFlag}
          countClass="text-[#8B5CF6] bg-[#F3ECFF] dark:bg-[#8B5CF6]/20"
        >
          {blockedList.length === 0 ? (
            <AttentionEmpty />
          ) : (
            blockedList.map((t) => (
              <div
                key={t.id}
                className="rounded-[10px] border border-border/60 border-l-4 border-l-[#8B5CF6] p-3"
              >
                <div className="text-[13.5px] font-semibold text-[#343C6A] dark:text-foreground truncate">
                  {t.title}
                </div>
                <div className="flex items-center gap-1.5 mt-2">
                  <MSIcon
                    name="pause_circle"
                    className="h-[15px] w-[15px] text-[#8B5CF6]"
                  />
                  <span className="text-[11px] font-semibold text-[#8B5CF6]">
                    {t.active_blocker_count > 0
                      ? `${t.active_blocker_count} ta bloker`
                      : "Muddat to'xtatilgan"}
                  </span>
                </div>
              </div>
            ))
          )}
        </AttentionColumn>
      </div>

      {/* ── Eskalatsiya (preserved from prior dashboard) ──────────────── */}
      {escalatedList.length > 0 && (
        <Card className={CARD}>
          <CardContent className="p-5">
            <div className="flex items-center gap-2 mb-3.5">
              <MSIcon name="priority_high" className="h-5 w-5 text-[#FF64C8]" />
              <span className="text-[15px] font-bold text-[#343C6A] dark:text-foreground">
                Eskalatsiya qilingan topshiriqlar
              </span>
            </div>
            <ul className="flex flex-col gap-2">
              {escalatedList.map((t) => (
                <li
                  key={t.id}
                  className="flex items-center gap-3 rounded-[10px] border border-[#8B5CF6]/20 bg-[#8B5CF6]/5 px-3 py-2"
                >
                  <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-[#F97316]/15 text-[#F97316]">
                    {FLAG_LABEL.escalated}
                  </span>
                  <span className="flex-1 text-sm font-medium truncate">
                    {t.title}
                  </span>
                  <span className="text-xs text-muted-foreground truncate">
                    {t.creator_name ?? "—"} →{" "}
                    {t.assignees.map((a) => a.full_name).join(", ") || "—"}
                  </span>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}

      {/* Per-source task rollup — every number drills into the matching task
          list. Row order comes from /admin/task-sources drag-and-drop. Sits
          above the leaderboard: it answers "where is the work coming from",
          which leaders read before the per-person ranking. */}
      <LazyDashboardSection height={290}>
        <TaskSourceStatsTable />
      </LazyDashboardSection>

      {/* ── D2b leaderboard — Samaradorlik reytingi (report:view) ──────── */}
      {canLeaderboard && leaderboard && leaderboard.length > 0 && (
        <Card className={CARD}>
          <CardContent className="p-6">
            <div className="flex items-center justify-between mb-4">
              <Link href="/performance-rating" prefetch={false} className="text-base font-bold text-[#343C6A] hover:underline dark:text-foreground">
                Samaradorlik reytingi
              </Link>
            </div>
            <div className="flex flex-col gap-3.5">
              {leaderboard.map((u, i) => {
                // Rows are ordered by seniority level (ASC), so row 0 is no
                // longer the top scorer — scale bars off the real max.
                const max = Math.max(...leaderboard.map((x) => x.score), 1);
                const pct = Math.max(6, Math.round((u.score / max) * 100));
                const topScore = u.score === max;
                const rankColor = topScore
                  ? "text-[#DD5B00]"
                  : "text-muted-foreground";
                return (
                  <div key={u.id} className="flex items-center gap-4">
                    <div
                      className={cn(
                        "w-6 text-[15px] font-extrabold shrink-0",
                        rankColor,
                      )}
                    >
                      {i + 1}
                    </div>
                    <div className="w-9 h-9 shrink-0 overflow-hidden rounded-full bg-[linear-gradient(135deg,#16DBCC,#396AFF)] text-white flex items-center justify-center text-[13px] font-bold">
                      {u.avatar_url ? (
                        // UserOut already carries avatar_url (stream proxy); the
                        // leaderboard was dropping it and always showed initials.
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          src={u.avatar_url}
                          alt=""
                          loading="lazy"
                          decoding="async"
                          className="h-full w-full object-cover"
                        />
                      ) : (
                        initials(u.full_name)
                      )}
                    </div>
                    <div className="w-32 sm:w-40 shrink-0 min-w-0">
                      <div className="text-sm font-semibold text-[#343C6A] dark:text-foreground truncate">
                        {u.full_name}
                      </div>
                      {deptName(u.department_id ?? undefined) && (
                        <div className="text-[11px] text-muted-foreground truncate">
                          {deptName(u.department_id ?? undefined)}
                        </div>
                      )}
                    </div>
                    <div className="flex-1 h-2 rounded-md bg-muted overflow-hidden">
                      <div
                        className="h-full rounded-md bg-[linear-gradient(90deg,#16DBCC,#059669)]"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <div
                      className={cn(
                        "w-[52px] text-right text-sm font-extrabold shrink-0",
                        topScore
                          ? "text-[#059669]"
                          : "text-[#343C6A] dark:text-foreground",
                      )}
                    >
                      {u.score}
                    </div>
                  </div>
                );
              })}
            </div>
          </CardContent>
        </Card>
      )}

      {/* staff monitoring — default-deny widget, granted per user in the admin
          permission manager (staff:view). */}
      {canStaffMonitor && (
        <LazyDashboardSection height={420}>
          <StaffMonitorWidget />
        </LazyDashboardSection>
      )}

      {/* permission-gated region widget — sits beneath the task blocks; its
          "Hududiy tahlil" title lives inside the card (before the selects). */}
      {canRegionMap && (
        <LazyDashboardSection height={460}>
          <RegionMapWidget />
        </LazyDashboardSection>
      )}
    </div>
  );
}

function HeroPill({
  value,
  label,
  valueClass,
}: {
  value: number | string;
  label: string;
  valueClass: string;
}) {
  return (
    <div className="bg-white/10 rounded-[14px] px-4 py-3">
      <div
        className={cn("text-[22px] font-extrabold tracking-tight", valueClass)}
      >
        {value}
      </div>
      <div className="text-white/60 text-xs">{label}</div>
    </div>
  );
}
