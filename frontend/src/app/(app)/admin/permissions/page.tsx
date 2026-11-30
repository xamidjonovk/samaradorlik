"use client";

import { useState } from "react";
import { useAuthStore } from "@/store/authStore";
import { useHasPermission } from "@/hooks/use-permissions";
import { cn } from "@/lib/utils";
import { MSIcon } from "@/components/ui/ms-icon";
import { RoleMatrixTab } from "./_components/RoleMatrixTab";
import { UserOverridesTab } from "./_components/UserOverridesTab";
import { DepartmentOverridesTab } from "./_components/DepartmentOverridesTab";

// -------------------------------------------------------------------------
// Tab definitions
// -------------------------------------------------------------------------

const TABS = [
  { id: "roles", label: "Rollar", icon: "badge" },
  { id: "departments", label: "Bo'limlar", icon: "apartment" },
  { id: "users", label: "Foydalanuvchilar", icon: "person" },
] as const;

type TabId = (typeof TABS)[number]["id"];

/** Most specific layer first — the order the resolver applies them in. */
const PRECEDENCE = ["Foydalanuvchi", "Bo'lim", "Rol"] as const;

// -------------------------------------------------------------------------
// Page
// -------------------------------------------------------------------------

export default function PermissionsPage() {
  const user = useAuthStore((s) => s.user);
  // Use dynamic permission hook (projects-mhu9). Falls back to role check
  // while the query is loading (deny-by-default).
  const hasPermission = useHasPermission("admin:permissions");

  const [activeTab, setActiveTab] = useState<TabId>("roles");

  // Gate: deny if hook returns false (includes loading → false)
  // Super_admin always has this perm from the server escape hatch.
  if (!hasPermission && user?.role !== "super_admin") {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="text-center space-y-2">
          <p className="text-lg font-semibold">Ruxsat yo&apos;q</p>
          <p className="text-sm text-muted-foreground">
            Sizda bu sahifani ko&apos;rish uchun ruxsat mavjud emas.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-4 p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Ruxsatlarni boshqarish</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Rollar, bo&apos;limlar va foydalanuvchilar uchun ruxsatlar.
          </p>
        </div>

        {/* Precedence, as a chain rather than a sentence — this is the rule
            admins get wrong most often, so it stays visible on every tab. */}
        <div className="flex items-center gap-1.5 rounded-md border bg-muted/30 px-3 py-1.5 text-xs">
          <span className="text-muted-foreground">Kuchi:</span>
          {PRECEDENCE.map((step, i) => (
            <span key={step} className="flex items-center gap-1.5">
              {i > 0 && (
                <MSIcon
                  name="chevron_right"
                  className="text-[14px] text-muted-foreground/60"
                />
              )}
              <span
                className={cn(
                  "font-medium",
                  i === 0 ? "text-foreground" : "text-muted-foreground",
                )}
              >
                {step}
              </span>
            </span>
          ))}
        </div>
      </div>

      {/* Tab bar */}
      <div className="border-b border-border">
        <div className="flex gap-0">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={cn(
                "-mb-px flex items-center gap-1.5 border-b-2 px-4 py-2.5 text-sm font-medium transition-colors",
                activeTab === tab.id
                  ? "border-primary text-primary"
                  : "border-transparent text-muted-foreground hover:border-muted hover:text-foreground",
              )}
            >
              <MSIcon name={tab.icon} className="text-[17px]" />
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Tab panels */}
      <div>
        {activeTab === "roles" && <RoleMatrixTab />}
        {activeTab === "departments" && <DepartmentOverridesTab />}
        {activeTab === "users" && <UserOverridesTab />}
      </div>
    </div>
  );
}
