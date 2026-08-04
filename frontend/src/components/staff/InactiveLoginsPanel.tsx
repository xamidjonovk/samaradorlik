"use client";

import { useQuery } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { fetchInactiveLogins, type StaffInactiveLogin } from "@/lib/staffApi";

/**
 * «Tizimga kirmayotgan xodimlar» bo'limi.
 *
 * Faollik reytingidan alohida o'lchov: xodim topshiriq bajarmasligi mumkin,
 * lekin tizimga umuman kirmasligi boshqa muammo. Ro'yxat eng uzoq jim
 * turgandan boshlanadi va tepadagi qatorlar qizilroq ko'rinadi — ya'ni
 * tartibning o'zi ogohlantirish kuchini ko'taradi.
 */

function initials(name?: string) {
  if (!name) return "—";
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
}

/** Jimlik uzaygan sari qizarib boradigan bosqichlar. */
function tone(days: number | null) {
  if (days === null || days >= 30) {
    return {
      row: "border-[#EF4444]/45 bg-[#EF4444]/[0.10]",
      badge: "bg-[#EF4444] text-white",
      name: "text-[#B91C1C] dark:text-[#FCA5A5]",
      ring: "ring-[#EF4444]/50",
    };
  }
  if (days >= 14) {
    return {
      row: "border-[#F87171]/40 bg-[#F87171]/[0.07]",
      badge: "bg-[#F87171] text-white",
      name: "text-[#DC2626] dark:text-[#FCA5A5]",
      ring: "ring-[#F87171]/40",
    };
  }
  if (days >= 7) {
    return {
      row: "border-[#F59E0B]/40 bg-[#F59E0B]/[0.07]",
      badge: "bg-[#F59E0B] text-white",
      name: "text-[#B45309] dark:text-[#FCD34D]",
      ring: "ring-[#F59E0B]/40",
    };
  }
  if (days >= 3) {
    return {
      row: "border-[#FBBF24]/30 bg-[#FBBF24]/[0.05]",
      badge: "bg-[#FBBF24] text-[#78350F]",
      name: "text-[#343C6A] dark:text-foreground",
      ring: "ring-[#FBBF24]/30",
    };
  }
  return {
    row: "border-border/50",
    badge: "bg-muted text-muted-foreground",
    name: "text-[#343C6A] dark:text-foreground",
    ring: "ring-border",
  };
}

function idleLabel(days: number | null) {
  if (days === null) return "hech qachon";
  if (days === 0) return "bugun";
  return `${days} kun`;
}

function lastLoginLabel(iso: string | null) {
  if (!iso) return "tizimga hech kirmagan";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `oxirgi kirish: ${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()} ${pad(
    d.getHours(),
  )}:${pad(d.getMinutes())}`;
}

function Row({ user, rank }: { user: StaffInactiveLogin; rank: number }) {
  const t = tone(user.days_since);
  return (
    <div className={cn("flex items-center gap-3 rounded-[12px] border px-3 py-2.5", t.row)}>
      <span className="w-4 shrink-0 text-[13px] font-extrabold text-muted-foreground">{rank}</span>
      <span
        className={cn(
          "flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-full bg-[linear-gradient(135deg,#FCA5A5,#EF4444)] text-[12px] font-bold text-white ring-2",
          t.ring,
        )}
      >
        {user.avatar_url ? (
          // Rasm yuklangan bo'lsa foto, aks holda bosh harflar — StaffTree va
          // admin/users bilan bir xil kelishuv.
          // eslint-disable-next-line @next/next/no-img-element
          <img src={user.avatar_url} alt="" className="h-full w-full object-cover" />
        ) : (
          initials(user.full_name)
        )}
      </span>
      <span className="min-w-0 flex-1">
        <span className={cn("block truncate text-[13px] font-semibold", t.name)}>
          {user.full_name}
        </span>
        <span className="block truncate text-[11px] text-muted-foreground">
          {user.job_title ?? user.department_name ?? "—"}
        </span>
        <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-muted-foreground">
          {user.phone ? (
            <a href={`tel:${user.phone}`} className="font-medium hover:underline">
              📞 {user.phone}
            </a>
          ) : (
            <span>telefon yo&apos;q</span>
          )}
          <span className="opacity-70">{lastLoginLabel(user.last_login_at)}</span>
        </span>
      </span>
      <span
        className={cn(
          "shrink-0 rounded-full px-2.5 py-1 text-[11px] font-extrabold whitespace-nowrap",
          t.badge,
        )}
      >
        {idleLabel(user.days_since)}
      </span>
    </div>
  );
}

export default function InactiveLoginsPanel({
  limit = 10,
  className,
}: {
  limit?: number;
  className?: string;
}) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ["staff", "inactive-logins", limit],
    queryFn: () => fetchInactiveLogins(limit),
    staleTime: 60_000,
  });

  if (isLoading) return <Skeleton className={cn("h-64 rounded-[14px]", className)} />;
  if (isError || !data) return null;

  return (
    <div className={cn("min-w-0 rounded-[14px] border border-border/50 p-3.5", className)}>
      <div className="mb-3 flex flex-wrap items-center gap-1.5">
        <MSIcon name="person_off" className="h-4 w-4 text-[#EF4444]" />
        <span className="text-[13px] font-bold text-[#343C6A] dark:text-foreground">
          Tizimga kirmayotgan xodimlar
        </span>
        <span className="rounded-full bg-muted px-2 py-0.5 text-[11px] text-muted-foreground">
          eng uzoq kirmaganlar tepada
        </span>
      </div>

      {data.items.length === 0 ? (
        <p className="py-5 text-center text-xs text-muted-foreground">Ma&apos;lumot yo&apos;q</p>
      ) : (
        <div className="flex flex-col gap-2">
          {data.items.map((u, i) => (
            <Row key={u.id} user={u} rank={i + 1} />
          ))}
        </div>
      )}

      {data.total > data.items.length && (
        <p className="mt-2.5 text-[11px] text-muted-foreground">
          Jami {data.total} ta xodim — birinchi {data.items.length} tasi ko&apos;rsatilmoqda.
        </p>
      )}
    </div>
  );
}
