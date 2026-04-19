"use client";
import { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuthStore } from "@/store/authStore";
import { isAuthenticated } from "@/lib/auth";
import { NotificationBell } from "@/components/notifications/NotificationBell";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: "📊", roles: ["super_admin", "rahbar", "bolim_boshlighi"] },
  { href: "/kanban", label: "Kanban", icon: "📌", roles: null },
  { href: "/tasks", label: "Topshiriqlar", icon: "📋", roles: null },
  { href: "/calendar", label: "Kalendar", icon: "📅", roles: null },
  { href: "/reports", label: "Hisobotlar", icon: "📈", roles: ["super_admin", "rahbar", "bolim_boshlighi", "kuzatuvchi"] },
  { href: "/admin", label: "Admin", icon: "⚙️", roles: ["super_admin"] },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout, hydrate } = useAuthStore();

  useEffect(() => {
    hydrate();
    if (!isAuthenticated()) {
      router.push("/login");
    }
  }, [hydrate, router]);

  const visibleNav = NAV.filter((item) => !item.roles || (user && item.roles.includes(user.role)));

  return (
    <div className="flex h-screen bg-background overflow-hidden">
      <aside className="w-56 bg-sidebar text-sidebar-foreground border-r border-sidebar-border flex flex-col shrink-0">
        <div className="px-4 py-5 border-b border-sidebar-border">
          <div className="flex items-center gap-2">
            <span className="text-xl">🏛️</span>
            <div>
              <p className="text-xs font-bold leading-tight">Hokimiyat</p>
              <p className="text-[10px] leading-tight opacity-70">Samaradorlik Tizimi</p>
            </div>
          </div>
        </div>

        <nav className="flex-1 py-4 overflow-y-auto">
          {visibleNav.map((item) => {
            const active = pathname === item.href || pathname.startsWith(item.href + "/");
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-3 px-4 py-2.5 text-sm transition-colors",
                  active
                    ? "bg-sidebar-primary text-sidebar-primary-foreground font-semibold"
                    : "text-sidebar-foreground/70 hover:text-sidebar-foreground hover:bg-sidebar-accent"
                )}
              >
                <span className="text-base">{item.icon}</span>
                {item.label}
              </Link>
            );
          })}
        </nav>

        {user && (
          <div className="px-4 py-3 border-t border-sidebar-border">
            <div className="flex items-center gap-2 mb-2">
              <div className="w-7 h-7 rounded-full bg-sidebar-primary text-sidebar-primary-foreground flex items-center justify-center text-xs font-bold shrink-0">
                {user.full_name[0]}
              </div>
              <div className="overflow-hidden">
                <p className="text-xs font-medium truncate">{user.full_name}</p>
                <p className="text-[10px] truncate opacity-60">{user.role}</p>
              </div>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-xs opacity-70">
                Ball: <span className="text-sidebar-primary font-bold">{user.score}</span>
              </span>
              <Button
                variant="link"
                size="sm"
                onClick={logout}
                className="h-auto p-0 text-sidebar-foreground/60 hover:text-destructive"
              >
                Chiqish
              </Button>
            </div>
          </div>
        )}
      </aside>

      <div className="flex-1 flex flex-col overflow-hidden">
        <header className="h-12 bg-background border-b flex items-center justify-end px-6 gap-4 shrink-0">
          <NotificationBell />
        </header>

        <main className="flex-1 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
