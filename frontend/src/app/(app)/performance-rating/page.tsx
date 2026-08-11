"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { usersApi } from "@hokimiyat/shared/api";
import type { LeaderboardEntry } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { MSIcon } from "@/components/ui/ms-icon";
import { Skeleton } from "@/components/ui/skeleton";

function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join("").toUpperCase();
}

function lastLogin(value?: string | null) {
  return value ? new Intl.DateTimeFormat("uz-UZ", { dateStyle: "short", timeStyle: "short" }).format(new Date(value)) : "Kirmagan";
}

export default function PerformanceRatingPage() {
  const { data, isLoading } = useQuery({
    queryKey: ["users", "leaderboard", "full"],
    queryFn: () => usersApi.leaderboard({ limit: 200 }).then((r) => r.data as LeaderboardEntry[]),
  });

  return (
    <div className="space-y-5 p-4 sm:p-6">
      <div className="flex items-center gap-3">
        <Link href="/dashboard"><Button variant="ghost" size="icon" aria-label="Orqaga"><MSIcon name="arrow_back" className="h-5 w-5" /></Button></Link>
        <div>
          <h1 className="text-xl font-extrabold tracking-tight sm:text-2xl">Samaradorlik reytingi</h1>
          <p className="text-sm text-muted-foreground">Siz va bevosita yoki bilvosita bo‘ysunuvchi xodimlar</p>
        </div>
      </div>
      <Card className="overflow-x-auto rounded-[20px]">
        {isLoading ? <div className="space-y-3 p-5">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-14 w-full" />)}</div> : (
          <table className="w-full min-w-[1050px] text-sm">
            <thead className="border-b bg-muted/45 text-left text-xs text-muted-foreground">
              <tr>
                <th className="p-4">#</th><th className="p-4">Xodim</th><th className="p-4 text-right">Jami</th><th className="p-4 text-right">Bajarilgan</th><th className="p-4 text-right">Jarayonda</th><th className="p-4 text-right">Yangi</th><th className="p-4 text-right">Muddati o‘tgan</th><th className="p-4 text-right">Ball</th><th className="p-4">Oxirgi kirish</th>
              </tr>
            </thead>
            <tbody>
              {(data ?? []).map((user, index) => <tr key={user.id} className="border-b last:border-0 hover:bg-muted/25">
                <td className="p-4 font-bold text-muted-foreground">{index + 1}</td>
                <td className="p-4"><div className="flex items-center gap-3"><span className="flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-full bg-[#396AFF] text-xs font-bold text-white">{user.avatar_url ? <img src={user.avatar_url} alt="" className="h-full w-full object-cover" /> : initials(user.full_name)}</span><span><span className="block font-semibold">{user.full_name}</span><span className="block text-xs text-muted-foreground">{user.job_title || "Lavozim ko‘rsatilmagan"}</span></span></div></td>
                <td className="p-4 text-right font-semibold">{user.total_tasks}</td><td className="p-4 text-right text-emerald-600">{user.completed_tasks}</td><td className="p-4 text-right text-sky-600">{user.in_progress_tasks}</td><td className="p-4 text-right text-amber-600">{user.new_tasks}</td><td className="p-4 text-right font-semibold text-red-600">{user.overdue_tasks}</td><td className="p-4 text-right font-bold">{user.score}</td><td className="p-4 whitespace-nowrap text-muted-foreground">{lastLogin(user.last_login_at)}</td>
              </tr>)}
              {!data?.length && <tr><td colSpan={9} className="p-10 text-center text-muted-foreground">Ko‘rsatish uchun xodim topilmadi.</td></tr>}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
