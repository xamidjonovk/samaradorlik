"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useHasPermission } from "@/hooks/use-permissions";
import { fetchStaffTree, type StaffRange } from "@/lib/staffApi";
import { StaffTree } from "./_components/StaffTree";
import InactiveLoginsPanel from "@/components/staff/InactiveLoginsPanel";

const RANGES: StaffRange[] = [30, 90, 365];
const COLUMNS_KEY = "staff:columns";

export default function StaffPage() {
  const allowed = useHasPermission("staff:view");
  const [range, setRange] = useState<StaffRange>(90);
  const [columns, setColumns] = useState<1 | 2>(1);

  useEffect(() => {
    const saved = window.localStorage.getItem(COLUMNS_KEY);
    if (saved === "2") setColumns(2);
  }, []);

  useEffect(() => {
    window.localStorage.setItem(COLUMNS_KEY, String(columns));
  }, [columns]);

  const { data, isLoading } = useQuery({
    queryKey: ["staff", "tree"],
    queryFn: fetchStaffTree,
    staleTime: 30_000,
    enabled: allowed,
  });

  if (!allowed) {
    return (
      <div className="p-6">
        <div className="rounded-lg border border-slate-200 p-8 text-center dark:border-slate-700">
          <p className="font-medium">Ruxsat yo&apos;q</p>
          <p className="mt-1 text-sm text-slate-500">
            Bu bo&apos;limni ko&apos;rish uchun administratordan ruxsat so&apos;rang.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4 p-4 sm:p-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Xodimlar nazorati</h1>
          <p className="text-sm text-slate-500">
            {data?.scope === "all" ? "Butun tashkilot" : "Mening bo'limim"}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap rounded-md border border-slate-200 dark:border-slate-700">
            {RANGES.map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => setRange(r)}
                aria-pressed={range === r}
                className={`px-3 py-1.5 text-sm ${
                  range === r ? "bg-slate-900 text-white dark:bg-slate-100 dark:text-slate-900" : ""
                }`}
              >
                {r} kun
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => setColumns((c) => (c === 1 ? 2 : 1))}
            className="hidden rounded-md border border-slate-200 px-3 py-1.5 text-sm md:block dark:border-slate-700"
          >
            {columns === 1 ? "2 ustun" : "1 ustun"}
          </button>
        </div>
      </header>

      {/* Daraxtdan oldin: tizimga umuman kirmayotgan xodim daraxtning ichida
          ko'zga tashlanmaydi, shuning uchun alohida va yuqorida. */}
      <InactiveLoginsPanel limit={20} />

      {isLoading ? (
        <p className="text-sm text-slate-500">Yuklanmoqda…</p>
      ) : (
        <StaffTree roots={data?.roots ?? []} range={range} columns={columns} />
      )}
    </div>
  );
}
