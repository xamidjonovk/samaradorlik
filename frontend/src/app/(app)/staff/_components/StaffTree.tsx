"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  fetchActivity,
  fetchMemberTaskStats,
  fetchRollup,
  type MemberTaskStats,
  type StaffDeptNode,
  type StaffMember,
  type StaffRange,
} from "@/lib/staffApi";
import { ActivityHeatmap } from "./ActivityHeatmap";

/**
 * Bo'limdagi JAMI xodim — ichki bo'linmalar bilan birga.
 *
 * `member_count` faqat o'sha bo'limning o'z a'zolarini sanaydi, shuning uchun
 * "Hokimlik apparati — 1 xodim" ko'rinardi, garchi ostida yana uchtasi
 * turgan bo'lsa ham. Rahbarga kerak bo'lgan son — butun shoxdagi odam soni.
 */
function totalMembers(node: StaffDeptNode): number {
  return (
    node.member_count + node.children.reduce((sum, c) => sum + totalMembers(c), 0)
  );
}

/** Shoxdagi barcha xodim id lari — statistikani bitta so'rovda olish uchun. */
function collectMemberIds(node: StaffDeptNode): string[] {
  const ids: string[] = [];
  const walkMember = (m: StaffMember) => {
    ids.push(m.id);
    m.reports.forEach(walkMember);
  };
  node.heads.forEach(walkMember);
  node.children.forEach((c) => ids.push(...collectMemberIds(c)));
  return ids;
}

function initials(name: string): string {
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
}

/** Photo when uploaded, initials circle otherwise — matches admin/users and org-tree. */
function MemberAvatar({ member }: { member: StaffMember }) {
  return (
    <div className="flex h-8 w-8 shrink-0 items-center justify-center overflow-hidden rounded-full bg-slate-200 text-[11px] font-semibold text-slate-600 dark:bg-slate-700 dark:text-slate-300">
      {member.avatar_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={member.avatar_url}
          alt=""
          className="h-full w-full object-cover"
        />
      ) : (
        <span>{initials(member.full_name)}</span>
      )}
    </div>
  );
}

/** Topshiriq holati — xodim ismi ostidagi ixcham qator. */
function TaskStatsLine({ stats }: { stats?: MemberTaskStats }) {
  if (!stats) return null;
  if (stats.total === 0) {
    return (
      <div className="mt-1 text-[11px] text-slate-400">
        Topshiriq biriktirilmagan
      </div>
    );
  }
  const chips: { label: string; value: number; cls: string }[] = [
    { label: "jami", value: stats.total, cls: "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300" },
    { label: "bajarilgan", value: stats.completed, cls: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300" },
    { label: "bajarilmagan", value: stats.open, cls: "bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300" },
    { label: "kechikkan", value: stats.overdue, cls: "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300" },
  ];
  return (
    <div className="mt-1 flex flex-wrap items-center gap-1">
      {chips.map((c) =>
        // Nol qiymatli «kechikkan» chizilmaydi — yaxshi holatni qizil bilan
        // ta'kidlash noto'g'ri signal berardi.
        c.value === 0 && c.label === "kechikkan" ? null : (
          <span
            key={c.label}
            className={`rounded px-1.5 py-0.5 text-[10.5px] font-medium tabular-nums ${c.cls}`}
          >
            {c.label}: {c.value}
          </span>
        ),
      )}
    </div>
  );
}

function MemberRow({
  member,
  range,
  depth,
  stats,
}: {
  member: StaffMember;
  range: StaffRange;
  depth: number;
  stats: Record<string, MemberTaskStats>;
}) {
  const [open, setOpen] = useState(false);
  const { data } = useQuery({
    queryKey: ["staff", "activity", member.id, range],
    queryFn: () => fetchActivity([member.id], range),
    staleTime: 60_000,
  });
  const days = data?.[0]?.days ?? [];
  const total = data?.[0]?.total_score ?? 0;

  return (
    <div style={{ marginLeft: depth * 16 }} className="border-l border-slate-200 pl-3 dark:border-slate-700">
      <div className="flex items-center gap-3 py-1.5">
        {member.reports.length > 0 ? (
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            className="text-xs text-slate-500 hover:text-slate-900 dark:hover:text-slate-100"
          >
            {open ? "▾" : "▸"}
          </button>
        ) : (
          <span className="w-3" />
        )}
        <MemberAvatar member={member} />
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{member.full_name}</div>
          {member.job_title ? (
            <div className="truncate text-xs text-slate-500">{member.job_title}</div>
          ) : null}
          <TaskStatsLine stats={stats[member.id]} />
        </div>
        <div className="hidden sm:block">
          <ActivityHeatmap days={days} range={range} compact />
        </div>
        <div className="w-12 text-right text-xs tabular-nums text-slate-500">{total}</div>
      </div>
      {open
        ? member.reports.map((r) => (
            <MemberRow
              key={r.id}
              member={r}
              range={range}
              depth={depth + 1}
              stats={stats}
            />
          ))
        : null}
    </div>
  );
}

function DeptBlock({
  node,
  range,
  stats,
}: {
  node: StaffDeptNode;
  range: StaffRange;
  stats: Record<string, MemberTaskStats>;
}) {
  const [open, setOpen] = useState(false);
  const { data: rollup } = useQuery({
    queryKey: ["staff", "rollup", node.id, range],
    queryFn: () => fetchRollup(node.id, range),
    staleTime: 60_000,
  });

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4 dark:border-slate-700 dark:bg-slate-900">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full items-start justify-between gap-3 text-left"
      >
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-xs text-slate-500">{open ? "▾" : "▸"}</span>
            <h3 className="truncate font-semibold">{node.name}</h3>
          </div>
          <p className="mt-0.5 text-xs text-slate-500">
            {/* Ichki bo'linmalar bilan birga JAMI xodim. Bo'linma soni olib
                tashlandi — rahbarga «nechta odam» kerak, «nechta quti» emas. */}
            {totalMembers(node)} xodim
          </p>
        </div>
        <div className="shrink-0 text-right">
          <ActivityHeatmap days={rollup?.days ?? []} range={range} compact />
          <div className="mt-1 text-xs tabular-nums text-slate-500">
            {rollup?.total_score ?? 0} ball
          </div>
        </div>
      </button>

      {open ? (
        <div className="mt-3 space-y-1">
          {node.heads.map((h) => (
            <MemberRow key={h.id} member={h} range={range} depth={0} stats={stats} />
          ))}
          {node.children.map((c) => (
            <div key={c.id} className="mt-3">
              <DeptBlock node={c} range={range} stats={stats} />
            </div>
          ))}
        </div>
      ) : null}
    </section>
  );
}

export function StaffTree({
  roots,
  range,
  columns,
}: {
  roots: StaffDeptNode[];
  range: StaffRange;
  columns: 1 | 2;
}) {
  // Butun daraxtdagi xodimlar uchun BITTA so'rov. Qator ochilganda emas,
  // oldindan — statistika yopiq bo'lim ichida ham kerak bo'lishi mumkin va
  // qator-qator so'rov yuborish daraxt kattalashganda sekinlashtiradi.
  const memberIds = roots.flatMap(collectMemberIds);
  const { data: stats } = useQuery({
    queryKey: ["staff", "task-stats", memberIds.join(",")],
    queryFn: () => fetchMemberTaskStats(memberIds),
    enabled: memberIds.length > 0,
    staleTime: 60_000,
  });

  return (
    <div className={`grid gap-4 ${columns === 2 ? "md:grid-cols-2" : "grid-cols-1"}`}>
      {roots.map((r) => (
        <DeptBlock key={r.id} node={r} range={range} stats={stats ?? {}} />
      ))}
    </div>
  );
}
