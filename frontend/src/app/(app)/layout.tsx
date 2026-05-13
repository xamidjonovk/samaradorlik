"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import Cookies from "js-cookie";
import type { AxiosError } from "axios";
import { MSIcon } from "@/components/ui/ms-icon";
import { usersApi } from "@hokimiyat/shared/api";
import { clearTokens } from "@/lib/auth";
import { audioRecorder } from "@/lib/audioRecorderStore";
import { useAuthStore } from "@/store/authStore";
import { useVisibilityRefresh } from "@/hooks/use-visibility-refresh";
import { NotificationBell } from "@/components/notifications/NotificationBell";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import type { User } from "@hokimiyat/shared/types";
import { cn } from "@/lib/utils";

function AuthSplash() {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex min-h-screen items-center justify-center bg-background"
    >
      <div className="flex flex-col items-center gap-3">
        <div
          className="h-10 w-10 animate-spin rounded-full border-2 border-muted-foreground/30 border-t-primary"
          aria-hidden
        />
        <p className="text-sm text-muted-foreground">Tekshirilmoqda...</p>
      </div>
    </div>
  );
}

function AuthError({
  status,
  onRetry,
  onLogout,
}: {
  status: number | null;
  onRetry: () => void;
  onLogout: () => void;
}) {
  const isServer = status !== null && status >= 500;
  const title =
    status === null
      ? "Tarmoq xatosi"
      : isServer
        ? "Server ishlamayapti"
        : "Xato";
  const detail =
    status === null
      ? "Internet aloqasini tekshiring va qayta urinib ko‘ring."
      : isServer
        ? `Server javob bermayapti (${status}). Biroz kutib qayta urinib ko‘ring.`
        : `Kutilmagan xato (${status}).`;
  return (
    <div
      role="alert"
      className="flex min-h-screen items-center justify-center bg-background p-6"
    >
      <div className="max-w-sm w-full text-center space-y-4">
        <div className="text-4xl">⚠️</div>
        <h1 className="text-lg font-semibold">{title}</h1>
        <p className="text-sm text-muted-foreground">{detail}</p>
        <div className="flex gap-2 justify-center pt-2">
          <Button onClick={onRetry}>Qayta urinish</Button>
          <Button variant="outline" onClick={onLogout}>
            Chiqish
          </Button>
        </div>
      </div>
    </div>
  );
}

type NavItem = {
  href: string;
  label: string;
  icon: string;
  roles: string[] | null;
  permission?: (u: User) => boolean;
};

const NAV: NavItem[] = [
  {
    href: "/dashboard",
    label: "Dashboard",
    icon: "dashboard",
    roles: ["super_admin", "rahbar", "bolim_boshlighi"],
  },
  { href: "/kanban", label: "Kanban", icon: "view_kanban", roles: null },
  { href: "/tasks", label: "Topshiriqlar", icon: "task_alt", roles: null },
  { href: "/calendar", label: "Kalendar", icon: "calendar_month", roles: null },
  { href: "/meetings", label: "Yig'ilishlar", icon: "mic", roles: null },
  {
    href: "/review",
    label: "Ko'rib chiqish",
    icon: "rate_review",
    roles: ["reviewer", "super_admin", "rahbar"],
  },
  {
    href: "/reports",
    label: "Hisobotlar",
    icon: "monitoring",
    roles: ["super_admin", "rahbar", "bolim_boshlighi", "kuzatuvchi"],
  },
  {
    href: "/messaging",
    label: "Manual xabar",
    icon: "mail",
    roles: null,
    permission: (u) => u.role === "super_admin" || !!u.can_send_manual_fcm,
  },
  {
    href: "/startups",
    label: "Startaplar",
    icon: "rocket_launch",
    roles: null,
  },
  { href: "/admin", label: "Admin", icon: "settings", roles: ["super_admin"] },
];

function SidebarBody({
  visibleNav,
  pathname,
  onNavigate,
}: {
  visibleNav: NavItem[];
  pathname: string;
  onNavigate?: () => void;
}) {
  return (
    <div className="relative flex h-full w-full flex-col overflow-hidden bg-[#154273] text-white">
      <div className="px-4 py-5 border-b border-white/15 flex items-center gap-3">
        <img
          src="/Emblem_of_Uzbekistan.svg"
          alt=""
          aria-hidden
          draggable={false}
          className="h-11 w-auto shrink-0 select-none"
        />
        <div className="min-w-0">
          <p className="text-[10px] uppercase tracking-[0.18em] text-white/70">
            O&apos;zbekiston Respublikasi
          </p>
          <p className="text-sm font-semibold tracking-wide">
            Toshkent Viloyati Hokimligi
          </p>
        </div>
      </div>

      <nav className="flex-1 py-3 overflow-y-auto">
        {visibleNav.map((item) => {
          const active =
            pathname === item.href || pathname.startsWith(item.href + "/");
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
              className={cn(
                "flex items-center gap-3 px-4 min-h-11 py-2.5 text-sm transition-colors border-l-2",
                active
                  ? "bg-[#0d2e51] text-white font-semibold border-[#94c11f]"
                  : "text-white/75 hover:text-white hover:bg-white/10 border-transparent",
              )}
            >
              <MSIcon name={item.icon} className="h-5 w-5 shrink-0" />
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-white/15 px-3 py-3 space-y-2.5">
        <div className="flex items-center gap-2">
          <img
            src="/RaqamliVazirlik.webp"
            alt=""
            aria-hidden
            draggable={false}
            className="h-8 w-8 object-contain shrink-0 select-none"
          />
          <p className="text-[10px] leading-tight text-white/85">
            O‘zbekiston Respublikasi Raqamli texnologiyalar vazirligi
          </p>
        </div>
        <div className="flex items-center gap-2">
          <img
            src="/RAQAMLI.webp"
            alt=""
            aria-hidden
            draggable={false}
            className="h-8 w-8 object-contain shrink-0 select-none"
          />
          <p className="text-[10px] leading-tight text-white/85">
            Raqamli hukumat loyihalarini boshqarish markazi
          </p>
        </div>
        <div className="flex items-center gap-2">
          <img
            src="/IT-PARK.svg"
            alt=""
            aria-hidden
            draggable={false}
            className="h-8 object-contain shrink-0 select-none"
          />
        </div>
      </div>
    </div>
  );
}

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout, hydrate, setUser } = useAuthStore();

  // Proactively refresh the access token when returning to a backgrounded tab.
  useVisibilityRefresh();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [authStatus, setAuthStatus] = useState<"checking" | "authed" | "error">(
    "checking",
  );
  const [errorStatus, setErrorStatus] = useState<number | null>(null);
  const [retryNonce, setRetryNonce] = useState(0);

  const verify = useCallback(() => {
    setAuthStatus("checking");
    setErrorStatus(null);
    setRetryNonce((n) => n + 1);
  }, []);

  // Warn before unloading the tab while a recording is in flight. SPA
  // navigation does not unmount AppLayout so the recorder keeps running;
  // this only fires on hard reload, tab close, and external navigation —
  // exactly the cases where audio cannot be recovered.
  useEffect(() => {
    const handler = (e: BeforeUnloadEvent) => {
      if (!audioRecorder.isActive()) return;
      e.preventDefault();
      e.returnValue = "";
      return "";
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, []);

  useEffect(() => {
    let cancelled = false;
    hydrate();

    const hasRefresh = !!Cookies.get("refresh_token");
    if (!hasRefresh) {
      router.replace("/login");
      return;
    }

    usersApi
      .me()
      .then((res) => {
        if (cancelled) return;
        setUser(res.data as User);
        setAuthStatus("authed");
      })
      .catch((err: AxiosError) => {
        if (cancelled) return;
        const status = err.response?.status ?? null;
        // Auth-class failure ⇒ session unusable; force re-login.
        // No response (network) or 5xx ⇒ server-side issue; show retry UI, keep tokens.
        if (status === 401 || status === 403) {
          clearTokens();
          router.replace("/login");
          return;
        }
        setErrorStatus(status);
        setAuthStatus("error");
      });

    return () => {
      cancelled = true;
    };
  }, [hydrate, router, setUser, retryNonce]);

  // Close drawer on route change
  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  if (authStatus === "checking") {
    return <AuthSplash />;
  }
  if (authStatus === "error") {
    return (
      <AuthError
        status={errorStatus}
        onRetry={verify}
        onLogout={() => {
          clearTokens();
          router.replace("/login");
        }}
      />
    );
  }

  const visibleNav = NAV.filter((item) => {
    if (item.permission) return user ? item.permission(user) : false;
    if (!item.roles) return true;
    return !!user && item.roles.includes(user.role);
  });

  return (
    <div className="flex h-screen bg-background overflow-hidden">
      <aside className="hidden md:flex w-[294px] shrink-0">
        <SidebarBody visibleNav={visibleNav} pathname={pathname} />
      </aside>

      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent side="left" className="p-0 w-64 sm:max-w-xs">
          <SheetTitle className="sr-only">Navigatsiya</SheetTitle>
          <SidebarBody
            visibleNav={visibleNav}
            pathname={pathname}
            onNavigate={() => setMobileOpen(false)}
          />
        </SheetContent>
      </Sheet>

      <div className="flex-1 flex flex-col overflow-hidden min-w-0">
        <header className="h-14 bg-white border-b border-[#e6e6e6] flex items-center justify-between px-3 md:px-6 gap-2 md:gap-4 shrink-0">
          <Button
            variant="ghost"
            size="icon"
            className="md:hidden h-10 w-10"
            onClick={() => setMobileOpen(true)}
            aria-label="Menyu"
          >
            <MSIcon name="menu" className="h-5 w-5" />
          </Button>
          <div className="flex items-center gap-2 md:gap-4 ml-auto">
            <NotificationBell />
            {user && (
              <div className="flex items-center gap-2 md:gap-3 pl-2 md:pl-3 md:border-l border-[#e6e6e6]">
                <div className="w-8 h-8 rounded-full bg-[#154273] text-white flex items-center justify-center text-xs font-bold shrink-0">
                  {user.full_name[0]}
                </div>
                <div className="hidden sm:block leading-tight min-w-0">
                  <p className="text-xs font-semibold text-[#0a0a0a] truncate max-w-[160px]">
                    {user.full_name}
                  </p>
                  <p className="text-[10px] uppercase tracking-wider text-[#535353] truncate">
                    {user.role}
                  </p>
                </div>
                <span className="hidden md:inline-flex items-center gap-1 text-xs text-[#535353] border-l border-[#e6e6e6] pl-3">
                  Ball:
                  <span className="font-bold text-[#154273]">{user.score}</span>
                </span>
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={logout}
                  aria-label="Chiqish"
                  className="h-9 w-9 text-[#535353] hover:text-[#a90061] hover:bg-[#fbe8f0]"
                >
                  <MSIcon name="logout" className="h-5 w-5" />
                </Button>
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
}
