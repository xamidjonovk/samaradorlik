"use client";

import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { problemsApi } from "@hokimiyat/shared/api";
import type { ProblemCase, ProblemListResponse } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { MSIcon } from "@/components/ui/ms-icon";
import { ProblemCard } from "@/components/problems/problem-shared";

/** A lazy dashboard section for leaders. The dashboard page owns placement and
 * role gating; this component intentionally makes no assumptions about it. */
export function ProblemLeaderWidget() {
  const router = useRouter();
  const inbox = useQuery({ queryKey: ["leader-problems"], queryFn: () => problemsApi.leaderInbox({ limit: 5 }).then((r) => r.data as ProblemCase[] | ProblemListResponse) });
  const items = Array.isArray(inbox.data) ? inbox.data : inbox.data?.items ?? [];
  if (inbox.isError) return null;
 return (
    <section
      aria-labelledby="leader-problems-title"
      className="overflow-hidden rounded-[20px] border border-white/15 bg-slate-950/90 p-3 shadow-[0_18px_45px_-34px_rgba(15,23,42,0.75)] backdrop-blur-sm sm:p-4"
    >
      <div className="relative overflow-hidden rounded-[16px] border border-cyan-200/20 bg-gradient-to-br from-slate-900/95 via-slate-900/80 to-slate-800/75 p-4">
        <div className="absolute right-0 top-0 h-28 w-28 translate-x-5 translate-y-[-10px] rounded-full bg-cyan-300/15 blur-3xl" />
        <div className="absolute left-0 top-1/2 h-16 w-16 -translate-x-4 -translate-y-1/2 rounded-full bg-violet-400/10 blur-2xl" />
        <div className="relative flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between sm:gap-4">
          <div className="min-w-0">
            <p
              id="leader-problems-title"
              className="text-[11px] font-semibold uppercase tracking-[0.2em] text-slate-200"
            >
              Rahbar uchun intellektual signal
            </p>
            <h2 className="mt-1 text-xl font-bold">Muammolar</h2>
            <p className="mt-1 text-sm leading-6 text-slate-200/80">
              Dalillar yig‘ilib, xulosasi yetarli bo‘lgach — alohida karta orqali sizga chiqadi.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span className="rounded-full bg-cyan-300/20 px-3 py-1 text-xs font-semibold text-cyan-100">
              {items.length ? `${items.length} ta holat` : "Bo‘sh"}
            </span>
            <Button
              size="sm"
              variant="outline"
              onClick={() => router.push("/problems")}
              className="border-cyan-200/40 bg-cyan-200/10 text-cyan-100 hover:bg-cyan-200/20"
            >
              Barcha holatlar
            </Button>
          </div>
        </div>
      </div>

      <div className="mt-3 rounded-[16px] border border-white/15 bg-slate-950/70 p-3 sm:p-4">
        {inbox.isLoading ? (
          <div className="space-y-2">
            <Skeleton className="h-24 w-full rounded-xl bg-cyan-300/15" />
            <Skeleton className="h-24 w-full rounded-xl bg-cyan-300/15" />
          </div>
        ) : items.length ? (
          <div className="grid gap-3 xl:grid-cols-2">
            {items.slice(0, 4).map((problem) => (
              <ProblemCard
                key={problem.id}
                problem={problem}
                onOpen={() => router.push(`/problems/${problem.id}`)}
              />
            ))}
          </div>
        ) : (
          <div className="rounded-xl border border-dashed border-white/20 bg-white/5 p-5 text-center text-sm text-slate-200/75">
            <MSIcon
              name="verified"
              className="mx-auto mb-2 h-6 w-6 text-cyan-200"
            />
            <p>
              Ko‘rib chiqishingizni kutayotgan muammoli vaziyat hozircha yo‘q.
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
