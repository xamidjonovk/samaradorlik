"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { MSIcon } from "@/components/ui/ms-icon";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import InactiveLoginsPanel from "@/components/staff/InactiveLoginsPanel";
import {
  fetchStaffSummary,
  type StaffRange,
  type StaffRankedDept,
  type StaffRankedUser,
} from "@/lib/staffApi";

// Matches the dashboard's local CARD token so the widget sits flush with the
// surrounding blocks instead of introducing a second card style.
const CARD =
  "bg-card rounded-[20px] shadow-[0_12px_32px_-20px_rgba(20,24,60,.28)] border border-border/40";

const RANGES: StaffRange[] = [30, 90, 365];

function initials(name?: string) {
  if (!name) return "—";
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
}

/** Inline sparkline — normalised to the row's own peak so a quiet user still
 *  shows shape rather than a flat line. */
function Sparkline({ values, className }: { values: number[]; className?: string }) {
  if (values.length === 0) return null;
  const max = Math.max(...values, 1);
  // Cap the bar count so a 365-day window stays legible at widget width.
  const step = Math.max(1, Math.ceil(values.length / 32));
  const bars: number[] = [];
  for (let i = 0; i < values.length; i += step) {
    bars.push(Math.max(...values.slice(i, i + step)));
  }
  return (
    <div className={cn("flex h-6 items-end gap-[2px]", className)} aria-hidden="true">
      {bars.map((v, i) => (
        <div
          key={i}
          className="flex-1 rounded-[1px] bg-current"
          style={{
            height: `${Math.max(8, Math.round((v / max) * 100))}%`,
            opacity: v === 0 ? 0.18 : 0.55 + (v / max) * 0.45,
          }}
        />
      ))}
    </div>
  );
}

function StatTile({
  icon,
  label,
  value,
  tone,
}: {
  icon: string;
  label: string;
  value: string | number;
  tone: string;
}) {
  return (
    <div className="rounded-[14px] border border-border/50 bg-muted/30 px-3 py-2.5">
      <div className="flex items-center gap-1.5">
        <MSIcon name={icon} className={cn("h-4 w-4", tone)} />
        <span className="text-[11px] text-muted-foreground truncate">{label}</span>
      </div>
      <div className="mt-1 text-[20px] font-extrabold tracking-tight text-[#343C6A] dark:text-foreground">
        {value}
      </div>
    </div>
  );
}

function UserRow({
  user,
  rank,
  variant,
}: {
  user: StaffRankedUser;
  rank: number;
  variant: "top" | "low";
}) {
  const accent = variant === "top" ? "text-[#059669]" : "text-[#D97706]";
  return (
    <div className="flex items-center gap-3">
      <span className={cn("w-4 shrink-0 text-[13px] font-extrabold", accent)}>{rank}</span>
      <span
        className={cn(
          "flex h-8 w-8 shrink-0 items-center justify-center overflow-hidden rounded-full text-[11px] font-bold text-white",
          variant === "top"
            ? "bg-[linear-gradient(135deg,#16DBCC,#396AFF)]"
            : "bg-[linear-gradient(135deg,#FFB86B,#F97316)]",
        )}
      >
        {user.avatar_url ? (
          // Photo when uploaded, initials otherwise — matches StaffTree,
          // admin/users and org-tree. The gradient stays as the backdrop, so a
          // slow or broken image degrades to a coloured circle, not a gap.
          // eslint-disable-next-line @next/next/no-img-element
          <img src={user.avatar_url} alt="" className="h-full w-full object-cover" />
        ) : (
          initials(user.full_name)
        )}
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[13px] font-semibold text-[#343C6A] dark:text-foreground">
          {user.full_name}
        </span>
        <span className="block truncate text-[11px] text-muted-foreground">
          {user.department_name ?? user.job_title ?? "—"}
        </span>
      </span>
      <Sparkline values={user.trend} className={cn("w-14 shrink-0", accent)} />
      <span className="w-11 shrink-0 text-right">
        <span className={cn("block text-[13px] font-extrabold", accent)}>{user.score}</span>
        <span className="block text-[10px] text-muted-foreground">{user.active_days} kun</span>
      </span>
    </div>
  );
}

function DeptRow({
  dept,
  rank,
  variant,
}: {
  dept: StaffRankedDept;
  rank: number;
  variant: "top" | "low";
}) {
  const accent = variant === "top" ? "text-[#059669]" : "text-[#D97706]";
  const bar = variant === "top" ? "bg-[#059669]" : "bg-[#D97706]";
  return (
    <div className="flex items-center gap-3">
      <span className={cn("w-4 shrink-0 text-[13px] font-extrabold", accent)}>{rank}</span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[13px] font-semibold text-[#343C6A] dark:text-foreground">
          {dept.name}
        </span>
        <span className="block truncate text-[11px] text-muted-foreground">
          {dept.member_count} xodim · o&apos;rtacha {dept.avg_score}
        </span>
      </span>
      <Sparkline values={dept.trend} className={cn("w-14 shrink-0", accent)} />
      <span className={cn("w-11 shrink-0 text-right text-[13px] font-extrabold", accent)}>
        {dept.score}
      </span>
    </div>
  );
}

function Panel({
  title,
  icon,
  tone,
  children,
  empty,
}: {
  title: string;
  icon: string;
  tone: string;
  children: React.ReactNode;
  empty: boolean;
}) {
  return (
    <div className="min-w-0 flex-1 rounded-[14px] border border-border/50 p-3.5">
      <div className="mb-3 flex items-center gap-1.5">
        <MSIcon name={icon} className={cn("h-4 w-4", tone)} />
        <span className="text-[13px] font-bold text-[#343C6A] dark:text-foreground">{title}</span>
      </div>
      {empty ? (
        <p className="py-5 text-center text-xs text-muted-foreground">Ma&apos;lumot yo&apos;q</p>
      ) : (
        <div className="flex flex-col gap-3">{children}</div>
      )}
    </div>
  );
}

/**
 * Staff monitoring dashboard widget.
 *
 * Permission-gated by the caller on `staff:view` — a default-deny key granted
 * per user in the admin permission manager, so this renders for nobody until
 * an admin turns it on.
 */
export default function StaffMonitorWidget() {
  const [range, setRange] = useState<StaffRange>(30);

  const { data, isLoading, isError } = useQuery({
    queryKey: ["staff", "summary", range],
    queryFn: () => fetchStaffSummary(range),
    staleTime: 60_000,
  });

  if (isLoading) return <Skeleton className="h-[420px] rounded-[20px]" />;
  if (isError || !data) return null;

  const t = data.totals;

  return (
    <Card className={CARD}>
      <CardContent className="p-5 sm:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <MSIcon name="groups" className="h-5 w-5 text-[#396AFF]" />
            <span className="text-base font-bold text-[#343C6A] dark:text-foreground">
              Xodimlar nazorati
            </span>
            <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">
              {data.scope === "all" ? "Butun tashkilot" : "Mening bo'limim"}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <div className="flex overflow-hidden rounded-md border border-border">
              {RANGES.map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => setRange(r)}
                  aria-pressed={range === r}
                  className={cn(
                    "px-2.5 py-1 text-xs font-medium transition-colors",
                    range === r
                      ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900"
                      : "text-muted-foreground hover:bg-muted",
                  )}
                >
                  {r} kun
                </button>
              ))}
            </div>
            <Link
              href="/staff"
              className="text-xs font-semibold text-[#396AFF] hover:underline"
            >
              Batafsil
            </Link>
          </div>
        </div>

        {/* numbers first — headline counters before any ranking */}
        <div className="mb-4 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
          <StatTile icon="badge" label="Jami xodim" value={t.total_staff} tone="text-[#396AFF]" />
          <StatTile icon="bolt" label="Faol" value={t.active_staff} tone="text-[#059669]" />
          <StatTile
            icon="bedtime"
            label="Nofaol"
            value={t.inactive_staff}
            tone="text-[#D97706]"
          />
          <StatTile
            icon="account_tree"
            label="Bo'limlar"
            value={t.total_departments}
            tone="text-[#8B5CF6]"
          />
          <StatTile
            icon="trending_up"
            label="O'rtacha ball"
            value={t.avg_score_per_staff}
            tone="text-[#16DBCC]"
          />
        </div>

        <div className="flex flex-col gap-3 lg:flex-row">
          <Panel
            title="Eng faol xodimlar"
            icon="military_tech"
            tone="text-[#059669]"
            empty={data.top_users.length === 0}
          >
            {data.top_users.map((u, i) => (
              <UserRow key={u.id} user={u} rank={i + 1} variant="top" />
            ))}
          </Panel>
          <Panel
            title="Eng kam faol xodimlar"
            icon="trending_down"
            tone="text-[#D97706]"
            empty={data.low_users.length === 0}
          >
            {data.low_users.map((u, i) => (
              <UserRow key={u.id} user={u} rank={i + 1} variant="low" />
            ))}
          </Panel>
        </div>

        <div className="mt-3 flex flex-col gap-3 lg:flex-row">
          <Panel
            title="Eng faol bo'limlar"
            icon="workspace_premium"
            tone="text-[#059669]"
            empty={data.top_departments.length === 0}
          >
            {data.top_departments.map((d, i) => (
              <DeptRow key={d.id} dept={d} rank={i + 1} variant="top" />
            ))}
          </Panel>
          <Panel
            title="Eng kam faol bo'limlar"
            icon="south"
            tone="text-[#D97706]"
            empty={data.low_departments.length === 0}
          >
            {data.low_departments.map((d, i) => (
              <DeptRow key={d.id} dept={d} rank={i + 1} variant="low" />
            ))}
          </Panel>
        </div>

        {/* Kirish faolligi ballardan alohida o'lchov — shuning uchun alohida,
            butun kenglikdagi bo'lim. */}
        <InactiveLoginsPanel limit={8} className="mt-3" />

        {t.inactive_staff > 0 && (
          <p className="mt-3 text-[11px] text-muted-foreground">
            {t.inactive_staff} ta xodimda tanlangan davrda faollik qayd etilmagan — ular
            reytingga kiritilmagan.
          </p>
        )}
      </CardContent>
    </Card>
  );
}
