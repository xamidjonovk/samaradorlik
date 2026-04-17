"use client";
import { useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useAuthStore } from "@/store/authStore";
import { isAuthenticated } from "@/lib/auth";
import { NotificationBell } from "@/components/notifications/NotificationBell";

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
    <div className="flex h-screen bg-gray-50 overflow-hidden">
      {/* Sidebar */}
      <aside className="w-56 bg-slate-900 flex flex-col shrink-0">
        {/* Logo */}
        <div className="px-4 py-5 border-b border-slate-700">
          <div className="flex items-center gap-2">
            <span className="text-xl">🏛️</span>
            <div>
              <p className="text-white text-xs font-bold leading-tight">Hokimiyat</p>
              <p className="text-slate-400 text-[10px] leading-tight">Samaradorlik Tizimi</p>
            </div>
          </div>
        </div>

        {/* Nav */}
        <nav className="flex-1 py-4 overflow-y-auto">
          {visibleNav.map((item) => {
            const active = pathname === item.href || pathname.startsWith(item.href + "/");
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-3 px-4 py-2.5 text-sm transition-colors ${
                  active
                    ? "bg-orange-500 text-white font-semibold"
                    : "text-slate-400 hover:text-white hover:bg-slate-800"
                }`}
              >
                <span className="text-base">{item.icon}</span>
                {item.label}
              </Link>
            );
          })}
        </nav>

        {/* User footer */}
        {user && (
          <div className="px-4 py-3 border-t border-slate-700">
            <div className="flex items-center gap-2 mb-2">
              <div className="w-7 h-7 rounded-full bg-orange-500 flex items-center justify-center text-white text-xs font-bold shrink-0">
                {user.full_name[0]}
              </div>
              <div className="overflow-hidden">
                <p className="text-white text-xs font-medium truncate">{user.full_name}</p>
                <p className="text-slate-400 text-[10px] truncate">{user.role}</p>
              </div>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-slate-400 text-xs">Ball: <span className="text-orange-400 font-bold">{user.score}</span></span>
              <button onClick={logout} className="text-slate-500 hover:text-red-400 text-xs transition-colors">
                Chiqish
              </button>
            </div>
          </div>
        )}
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Top bar */}
        <header className="h-12 bg-white border-b border-slate-200 flex items-center justify-end px-6 gap-4 shrink-0">
          <NotificationBell />
        </header>

        {/* Page content */}
        <main className="flex-1 overflow-y-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
