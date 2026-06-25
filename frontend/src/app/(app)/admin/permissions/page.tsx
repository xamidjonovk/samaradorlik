"use client";

import { useState } from "react";
import { useAuthStore } from "@/store/authStore";
import { useHasPermission } from "@/hooks/use-permissions";
import { cn } from "@/lib/utils";
import { RoleMatrixTab } from "./_components/RoleMatrixTab";
import { UserOverridesTab } from "./_components/UserOverridesTab";

// -------------------------------------------------------------------------
// Tab definitions
// -------------------------------------------------------------------------

const TABS = [
  { id: "roles", label: "Rollar" },
  { id: "users", label: "Foydalanuvchilar" },
] as const;

type TabId = (typeof TABS)[number]["id"];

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
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Ruxsatlarni boshqarish</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Rollar uchun ruxsatlar matritsasi va foydalanuvchi ustidan belgilangan ruxsatlar.
        </p>
      </div>

      {/* Tab bar */}
      <div className="border-b border-border">
        <div className="flex gap-0">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={cn(
                "px-5 py-2.5 text-sm font-medium border-b-2 transition-colors",
                activeTab === tab.id
                  ? "border-primary text-primary"
                  : "border-transparent text-muted-foreground hover:text-foreground hover:border-muted"
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Tab panels */}
      <div>
        {activeTab === "roles" && <RoleMatrixTab />}
        {activeTab === "users" && <UserOverridesTab />}
      </div>
    </div>
  );
}
