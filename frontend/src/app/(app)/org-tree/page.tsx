"use client";

import { useQuery } from "@tanstack/react-query";
import { useHasPermission } from "@/hooks/use-permissions";
import { fetchOrgTree } from "@/lib/orgTreeApi";
import { MSIcon } from "@/components/ui/ms-icon";
import { OrgTreeView } from "./OrgTreeView";

export default function OrgTreePage() {
  const allowed = useHasPermission("org_tree:view");

  const { data, isLoading, isError } = useQuery({
    queryKey: ["org-tree"],
    queryFn: fetchOrgTree,
    enabled: allowed,
    staleTime: 30_000,
  });

  if (!allowed) {
    return (
      <div className="flex h-[60vh] flex-col items-center justify-center gap-2 text-slate-500">
        <MSIcon name="lock" className="text-4xl" />
        <p>Bu sahifani ko&apos;rish uchun ruxsatingiz yo&apos;q.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4 p-4">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="flex items-center gap-2 text-xl font-semibold">
            <MSIcon name="account_tree" className="text-2xl text-blue-600" />
            Tashkiliy daraxt
          </h1>
          <p className="text-sm text-slate-500">
            Bo&apos;lim ierarxiyasi, xodimlar va ularning joriy ish hajmi.
          </p>
        </div>
        {data && (
          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600">
            {data.scope === "all" ? "Butun tashkilot" : "Mening bo'limim"}
          </span>
        )}
      </header>

      {/* Legend */}
      <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600">
        <span className="flex items-center gap-1.5">
          <span className="h-3 w-3 rounded-full ring-2 ring-amber-400" /> Bo&apos;lim boshlig&apos;i
        </span>
        <span className="flex items-center gap-1.5">
          <MSIcon name="group" className="text-base text-slate-500" /> A&apos;zolar soni
        </span>
        <span className="flex items-center gap-1.5">
          <MSIcon name="hourglass_top" className="text-base text-slate-500" /> Joriy (jarayondagi) topshiriqlar
        </span>
        <span className="text-slate-400">b = ball · kartochkani tanlang → o&apos;ngda xodimlar</span>
      </div>

      {isLoading && <div className="py-20 text-center text-slate-400">Yuklanmoqda…</div>}
      {isError && (
        <div className="py-20 text-center text-red-500">Daraxtni yuklab bo&apos;lmadi.</div>
      )}
      {data && data.roots.length === 0 && (
        <div className="py-20 text-center text-slate-400">Ko&apos;rsatadigan bo&apos;lim yo&apos;q.</div>
      )}
      {data && data.roots.length > 0 && <OrgTreeView data={data} />}
    </div>
  );
}
