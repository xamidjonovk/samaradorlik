"use client";

/**
 * «Hisobotlar» — dashboardning yuqorisidagi kategoriya kafellari.
 *
 * Ko'rinish `TaskSourceStatsTable` bilan bir oilada: shaffof shisha sirt
 * (`backdrop-blur`) va uning ortidagi rangli dog'lar. Shisha «shisha» bo'lib
 * ko'rinishi uchun ortida rang bo'lishi SHART — tekis oq fon blur qilinganda
 * hech narsa o'zgarmaydi.
 *
 * Har bir kategoriya o'z rangini ID/nomidan barqaror oladi: ro'yxat
 * o'zgarganda kafel rangi sakramaydi, ya'ni foydalanuvchi ularni rang bo'yicha
 * eslab qoladi.
 */

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { dashboardFilesApi } from "@hokimiyat/shared/api";
import type { DashboardTicketCategory } from "@hokimiyat/shared/types";

import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { MSIcon } from "@/components/ui/ms-icon";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

//: Route segment for the null-category bucket. The API represents it as an
//: absent category_id, but a URL needs something to carry.
export const UNCATEGORIZED_SLUG = "kategoriyasiz";

export function categoryHref(id?: string | null): string {
  return `/dashboard-summaries/${id ?? UNCATEGORIZED_SLUG}`;
}

/** Kafel ranglari — dashboardning qolgan qismidagi palitra bilan bir xil. */
const TILES = [
  {
    icon: "folder_open",
    ring: "ring-[#4F6BED]/30",
    glow: "from-[#4F6BED]/25 to-[#7C3AED]/10",
    badge: "bg-gradient-to-br from-[#4F6BED] to-[#7C3AED] shadow-[0_10px_22px_-10px_rgba(79,107,237,.9)]",
    text: "text-[#3B4FCF] dark:text-[#A5B4FC]",
  },
  {
    icon: "insights",
    ring: "ring-[#10B981]/30",
    glow: "from-[#10B981]/25 to-[#0EA5A5]/10",
    badge: "bg-gradient-to-br from-[#10B981] to-[#0EA5A5] shadow-[0_10px_22px_-10px_rgba(16,185,129,.9)]",
    text: "text-[#047857] dark:text-[#6EE7B7]",
  },
  {
    icon: "monitoring",
    ring: "ring-[#F59E0B]/30",
    glow: "from-[#F59E0B]/25 to-[#F97316]/10",
    badge: "bg-gradient-to-br from-[#F59E0B] to-[#F97316] shadow-[0_10px_22px_-10px_rgba(245,158,11,.9)]",
    text: "text-[#B45309] dark:text-[#FCD34D]",
  },
  {
    icon: "donut_small",
    ring: "ring-[#06B6D4]/30",
    glow: "from-[#06B6D4]/25 to-[#3B82F6]/10",
    badge: "bg-gradient-to-br from-[#06B6D4] to-[#3B82F6] shadow-[0_10px_22px_-10px_rgba(6,182,212,.9)]",
    text: "text-[#0E7490] dark:text-[#67E8F9]",
  },
  {
    icon: "table_chart",
    ring: "ring-[#F43F5E]/30",
    glow: "from-[#F43F5E]/25 to-[#E11D48]/10",
    badge: "bg-gradient-to-br from-[#F43F5E] to-[#E11D48] shadow-[0_10px_22px_-10px_rgba(244,63,94,.9)]",
    text: "text-[#BE123C] dark:text-[#FDA4AF]",
  },
];

/** Nomdan barqaror rang — ro'yxat qayta tartiblansa ham kafel rangi o'zgarmaydi. */
function tileOf(key: string) {
  let hash = 0;
  for (const ch of key) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return TILES[hash % TILES.length];
}

export function SummaryTickets() {
  const { data: categories, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ["dashboard-ticket-categories"],
    queryFn: () =>
      dashboardFilesApi
        .ticketCategories()
        .then((r) => r.data as DashboardTicketCategory[]),
  });

  const list = categories ?? [];
  const total = list.reduce((sum, c) => sum + (c.ticket_count ?? 0), 0);

  return (
    <Card
      className={cn(
        "relative overflow-hidden rounded-[24px] border border-white/50 dark:border-white/10",
        "bg-gradient-to-br from-white/80 via-white/60 to-white/40",
        "dark:from-white/[.10] dark:via-white/[.06] dark:to-white/[.03]",
        "backdrop-blur-2xl shadow-[0_20px_60px_-24px_rgba(20,24,60,.45)]",
      )}
    >
      {/* Shisha ortidagi rang — blur aynan shuni sindiradi. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -top-24 -right-20 h-64 w-64 rounded-full bg-[#4F6BED]/25 blur-3xl"
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -bottom-28 -left-16 h-64 w-64 rounded-full bg-[#10B981]/20 blur-3xl"
      />

      <CardContent className="relative p-5 sm:p-7 space-y-5">
        <div className="flex items-center gap-3 flex-wrap">
          <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-[#4F6BED] to-[#7C3AED] shadow-[0_8px_20px_-8px_rgba(79,107,237,.9)]">
            <MSIcon name="lab_profile" className="h-6 w-6 text-white" />
          </span>
          <div className="min-w-0">
            <h2 className="text-xl sm:text-2xl font-extrabold tracking-tight text-[#343C6A] dark:text-foreground">
              Hisobotlar
            </h2>
            <p className="text-[13px] text-muted-foreground">
              Tasdiqlangan hisobot xulosalari — kategoriya bo&apos;yicha
            </p>
          </div>
          {total > 0 && (
            <span className="ml-auto rounded-full border border-white/60 dark:border-white/10 bg-white/50 dark:bg-white/10 px-3.5 py-1.5 text-[13px] font-bold text-[#343C6A] dark:text-foreground backdrop-blur-sm">
              {total} ta xulosa
            </span>
          )}
        </div>

        {isLoading ? (
          <div className="grid gap-4 grid-cols-1 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-32 rounded-[20px]" />
            ))}
          </div>
        ) : isError ? (
          <div className="rounded-[20px] border border-dashed border-red-300 bg-red-50/60 px-6 py-8 text-center dark:bg-red-950/15">
            <p className="mb-3 text-sm text-red-700 dark:text-red-300">
              Hisobotlarni yuklash vaqtincha amalga oshmadi.
            </p>
            <Button size="sm" variant="outline" disabled={isFetching} onClick={() => void refetch()}>
              {isFetching ? "Yuklanmoqda..." : "Qayta yuklash"}
            </Button>
          </div>
        ) : list.length === 0 ? (
          <div className="rounded-[20px] border border-dashed border-white/60 dark:border-white/15 bg-white/40 dark:bg-white/[.04] px-6 py-10 text-center backdrop-blur-sm">
            <MSIcon
              name="lab_profile"
              className="mx-auto mb-2 h-9 w-9 text-muted-foreground/60"
            />
            <p className="text-sm text-muted-foreground">
              Hali tasdiqlangan xulosa yo&apos;q
            </p>
          </div>
        ) : (
          // Never more than 4 across; narrower screens fall back to 2 and 1.
          <div className="grid gap-4 grid-cols-1 sm:grid-cols-2 lg:grid-cols-4">
            {list.map((c) => {
              const tile = tileOf(c.id ?? c.name);
              return (
                <Link
                  key={c.id ?? UNCATEGORIZED_SLUG}
                  href={categoryHref(c.id)}
                  prefetch={false}
                  className={cn(
                    "group relative overflow-hidden rounded-[20px] p-4 sm:p-5",
                    "border border-white/60 dark:border-white/10 bg-white/55 dark:bg-white/[.06]",
                    "backdrop-blur-xl ring-1 ring-inset",
                    tile.ring,
                    // 200ms — mikro-o'zaro ta'sir uchun tavsiya etilgan oraliq.
                    "transition-all duration-200 hover:-translate-y-1 hover:bg-white/80 dark:hover:bg-white/[.12]",
                    "hover:shadow-[0_18px_40px_-20px_rgba(20,24,60,.55)]",
                    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#4F6BED]",
                  )}
                >
                  {/* Kafelning o'z yorug'lik dog'i — hover'da kuchayadi. */}
                  <span
                    aria-hidden="true"
                    className={cn(
                      "pointer-events-none absolute -right-8 -top-10 h-28 w-28 rounded-full bg-gradient-to-br blur-2xl transition-opacity duration-200 opacity-70 group-hover:opacity-100",
                      tile.glow,
                    )}
                  />
                  <div className="relative flex items-start gap-3">
                    <span
                      className={cn(
                        "flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl",
                        tile.badge,
                      )}
                    >
                      <MSIcon name={tile.icon} className="h-5 w-5 text-white" />
                    </span>
                    <span className="min-w-0 flex-1 break-words text-[15px] font-bold leading-snug text-[#343C6A] dark:text-foreground">
                      {c.name}
                    </span>
                    <MSIcon
                      name="arrow_forward"
                      className="mt-1 h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-200 group-hover:translate-x-1"
                    />
                  </div>
                  <p className="relative mt-4 flex items-baseline gap-1.5">
                    <span
                      className={cn(
                        "text-[28px] font-black leading-none tabular-nums",
                        tile.text,
                      )}
                    >
                      {c.ticket_count}
                    </span>
                    <span className="text-[13px] font-medium text-muted-foreground">
                      ta xulosa
                    </span>
                  </p>
                </Link>
              );
            })}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export default SummaryTickets;
