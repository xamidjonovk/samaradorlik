"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import Cookies from "js-cookie";
// Structural type — avoids a direct `axios` dependency in the frontend package
// (axios is pulled in transitively via @hokimiyat/shared; not resolvable here
// under isolated node_modules in the container build).
type AxiosError = { response?: { status?: number } };
import { MSIcon } from "@/components/ui/ms-icon";
import { usersApi } from "@hokimiyat/shared/api";
import { clearTokens, isTelegramPromptDismissed } from "@/lib/auth";
import { audioRecorder } from "@/lib/audioRecorderStore";
import { useAuthStore } from "@/store/authStore";
import { useVisibilityRefresh } from "@/hooks/use-visibility-refresh";
import { useImpersonation } from "@/hooks/use-impersonation";
import { useAuthSync } from "@/hooks/use-auth-sync";
import { usePermissions } from "@/hooks/use-permissions";
import { NotificationBell } from "@/components/notifications/NotificationBell";
import { ReviewBadge } from "@/components/assistant/ReviewBadge";
import { OverdueBadge } from "@/components/tasks/OverdueBadge";
import { MajlisBadge } from "@/components/majlis/MajlisBadge";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet";
import type { User } from "@hokimiyat/shared/types";
import { cn } from "@/lib/utils";
import { firstPermittedHref, navKeyForPath } from "@/lib/navPermissions";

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
  // Fine-grained permission key (checked against the user's effective
  // permission set from /me/permissions). Makes the item admin-manageable.
  permissionKey?: string;
  // Sidebar-visibility key (`nav:<module>`), admin-managed per role,
  // department and user. Checked *in addition to* permissionKey: a user needs
  // both the nav key and the feature permission to see the item.
  navKey?: string;
  // Visible when the user holds *any* of these keys. For a parent whose
  // children are gated separately: a user granted only the manage key must
  // still see the group the manage page lives in.
  permissionAnyOf?: string[];
  // Optional sub-menu rendered as an indented, collapsible group.
  children?: NavItem[];
  // Optional trailing element (e.g. a pending-count badge). Rendered after
  // the label; the component decides for itself whether to show anything.
  badge?: React.ComponentType;
};

const NAV: NavItem[] = [
  {
    href: "/dashboard",
    navKey: "nav:dashboard",
    label: "Dashboard",
    icon: "dashboard",
    roles: null,
  },
  {
    href: "/problems",
    navKey: "nav:problems",
    label: "Muammolar",
    icon: "crisis_alert",
    roles: null,
    permissionKey: "problem:view_own",
  },
  {
    href: "/ai-hokimlik",
    navKey: "nav:ai_hokimlik",
    label: "AI Kengash",
    icon: "neurology",
    roles: null,
    permission: (u) => u.role === "super_admin" || (u.level ?? 9) <= 3,
  },
  {
    href: "/kanban",
    navKey: "nav:kanban",
    label: "Kanban",
    icon: "view_kanban",
    roles: null,
  },
  {
    href: "/tasks",
    navKey: "nav:tasks",
    label: "Topshiriqlar",
    icon: "task_alt",
    roles: null,
    // Kechikkan va bajarilmagan topshiriqlar soni. Nolda chizilmaydi.
    badge: OverdueBadge,
  },
  {
    href: "/calendar",
    navKey: "nav:calendar",
    label: "Kalendar",
    icon: "calendar_month",
    roles: null,
  },
  {
    href: "/majlis",
    navKey: "nav:majlis",
    label: "Majlislar",
    icon: "event",
    roles: null,
    // Bugungi, hali tugamagan majlislar soni. Nolda chizilmaydi.
    badge: MajlisBadge,
    children: [
      {
        href: "/majlis",
        label: "Kalendar",
        icon: "calendar_month",
        roles: null,
      },
      {
        href: "/majlis/meniki",
        label: "Mening majlislarim",
        icon: "person_check",
        roles: null,
      },
      { href: "/majlis/tarix", label: "Tarix", icon: "history", roles: null },
      // Ovozli yozuv + AI transkript bo'limi. Route ham, sahifa ham
      // o'zgarmadi — faqat menyudagi o'rni ko'chdi.
      { href: "/meetings", label: "Yig'ilishlar", icon: "mic", roles: null },
    ],
  },
  {
    href: "/review",
    navKey: "nav:review",
    label: "Ko'rib chiqish",
    icon: "rate_review",
    // Rol ro'yxati o'rniga RUXSAT. Ilgari bu yerda
    // `roles: ["reviewer","super_admin","rahbar"]` turardi, shuning uchun
    // bo'lim boshliqlari — topshiriq yarata oladigan, ya'ni bu ekran aynan
    // ular uchun mo'ljallangan xodimlar — menyuni umuman ko'rmasdi.
    // `task:create` bori ko'radi; admin panelidan berilgan yakka ruxsat ham
    // shu yerda ishlaydi, chunki `permSet` samarali ruxsatlar to'plami.
    roles: null,
    permissionKey: "task:create",
    // Yo'naltirilmagan topshiriqlar soni. Nol bo'lsa hech narsa chizmaydi.
    badge: ReviewBadge,
  },
  {
    href: "/reports",
    navKey: "nav:reports",
    label: "Hisobotlar",
    icon: "monitoring",
    roles: ["super_admin"],
  },
  {
    href: "/messaging",
    navKey: "nav:messaging",
    label: "Manual xabar",
    icon: "mail",
    roles: null,
    permission: (u) => u.role === "super_admin" || !!u.can_send_manual_fcm,
  },
  {
    href: "/initiatives",
    navKey: "nav:initiatives",
    label: "Tashabbuslar",
    icon: "lightbulb",
    roles: null,
    permissionKey: "initiative:view",
  },
  {
    href: "/region",
    navKey: "nav:region",
    label: "5 yillik tahlil",
    icon: "insights",
    roles: null,
    permissionKey: "region:view",
    children: [
      {
        href: "/region",
        label: "Umumiy ko'rinish",
        icon: "dashboard",
        roles: null,
        permissionKey: "region:view",
      },
      {
        href: "/region/grp",
        label: "ЯҲМ (Ялпи ҳудудий маҳсулот)",
        icon: "account_balance",
        roles: null,
        permissionKey: "region:view",
      },
      {
        href: "/region/block/1",
        label: "Demografiya va ijtimoiy",
        icon: "groups",
        roles: null,
        permissionKey: "region:view",
      },
      {
        href: "/region/block/2",
        label: "Iqtisodiyot",
        icon: "trending_up",
        roles: null,
        permissionKey: "region:view",
      },
      {
        href: "/region/block/3",
        label: "Resurslar va infratuzilma",
        icon: "water_drop",
        roles: null,
        permissionKey: "region:view",
      },
      {
        href: "/region/block/4",
        label: "Boshqaruv va innovatsiya",
        icon: "hub",
        roles: null,
        permissionKey: "region:view",
      },
      {
        href: "/region/rank",
        label: "Reyting va taqqoslash",
        icon: "leaderboard",
        roles: null,
        permissionKey: "region:view",
      },
      {
        href: "/region/map",
        label: "Interaktiv xarita",
        icon: "map",
        roles: null,
        permissionKey: "region:view",
      },
      {
        href: "/region/narx",
        label: "Narx monitoring",
        icon: "payments",
        roles: null,
        permissionKey: "region:view",
      },
      {
        href: "/region/forecast",
        label: "Prognoz 2026–2027",
        icon: "query_stats",
        roles: null,
        permissionKey: "region:view",
      },
      {
        href: "/region/ai",
        label: "AI tahlilchi",
        icon: "smart_toy",
        roles: null,
        permissionKey: "region:view",
      },
    ],
  },
  {
    href: "/virtual-office",
    navKey: "nav:virtual_office",
    label: "Virtual ofis",
    icon: "groups",
    roles: null,
    permissionKey: "virtual_office:view",
    children: [
      {
        href: "/virtual-office",
        label: "Ofis",
        icon: "co_present",
        roles: null,
        permissionKey: "virtual_office:view",
      },
      {
        href: "/virtual-office/history",
        label: "Tarix",
        icon: "history",
        roles: null,
        permissionKey: "virtual_office:view",
      },
    ],
  },
  {
    href: "/org-tree",
    navKey: "nav:org_tree",
    label: "Tashkiliy daraxt",
    icon: "account_tree",
    roles: null,
    // Default — faqat admin (super_admin). Boshqa rollarga admin paneldan
    // beriladi. Sidebar org_tree:view ruxsati bo'lmasa yashirin.
    permissionKey: "org_tree:view",
  },
  {
    href: "/staff",
    navKey: "nav:staff",
    label: "Xodimlar nazorati",
    icon: "groups",
    roles: null,
    // Default-deny — hech qanday rolga berilmagan. Faqat aniq staff:view
    // ruxsati bo'lgan foydalanuvchiga ko'rinadi.
    permissionKey: "staff:view",
  },
  {
    href: "/dashboard-files",
    navKey: "nav:dashboard_files",
    label: "Dashboard uchun",
    icon: "upload_file",
    roles: null,
    // Admin biriktirgan davriy Excel topshiriqlari — xodim shu yerda
    // to'ldiradi, boshqaruvchi esa "Boshqaruv" ostida biriktiradi. Ikkala
    // ruxsat ham admin paneldan beriladi.
    permissionAnyOf: ["dashboard_files:view", "dashboard_files:manage"],
    children: [
      {
        href: "/dashboard-files",
        label: "Mening topshiriqlarim",
        icon: "upload_file",
        roles: null,
        permissionKey: "dashboard_files:view",
      },
      {
        // Xodim o'ziga o'zi hisobot topshirig'ini yaratadi va xohlasa
        // faylni shu zahoti dashboardga chiqaradi.
        href: "/dashboard-files/self",
        label: "Rahbar dashboardiga",
        icon: "rocket_launch",
        roles: null,
        permissionKey: "dashboard_files:view",
      },
      {
        href: "/dashboard-files/manage",
        label: "Boshqaruv",
        icon: "table_view",
        roles: null,
        permissionKey: "dashboard_files:manage",
      },
    ],
  },
  {
    href: "/admin",
    navKey: "nav:admin",
    label: "Admin",
    icon: "settings",
    roles: ["super_admin"],
  },
];

function isItemActive(href: string, pathname: string): boolean {
  // "/region" is the overview leaf — match exactly so it doesn't light up for
  // every /region/* sub-route.
  if (href === "/region") return pathname === "/region";
  if (href === "/virtual-office") return pathname === "/virtual-office";
  // «Barcha topshiriqlar» — aynan `/tasks`. Kechikkanlar sahifalari uning
  // ostida turadi (`/tasks/kechikkan/...`), shuning uchun prefiks bo'yicha
  // solishtirilsa uchalasi bir vaqtda yonib turardi.
  if (href === "/tasks") return pathname === "/tasks";
  if (href === "/majlis") return pathname === "/majlis";
  // Same shape: the employee page is a leaf next to /dashboard-files/manage.
  if (href === "/dashboard-files") return pathname === "/dashboard-files";
  return pathname === href || pathname.startsWith(href + "/");
}

function NavLink({
  item,
  pathname,
  onNavigate,
  nested = false,
}: {
  item: NavItem;
  pathname: string;
  onNavigate?: () => void;
  nested?: boolean;
}) {
  const active = isItemActive(item.href, pathname);
  return (
    <Link
      href={item.href}
      prefetch={false}
      onClick={onNavigate}
      className={cn(
        "flex items-center gap-3 min-h-11 py-2.5 text-sm transition-colors border-l-2",
        nested ? "pl-12 pr-4 text-[13px]" : "px-4",
        active
          ? "bg-[#0d2e51] text-white font-semibold border-[#94c11f]"
          : "text-white/75 hover:text-white hover:bg-white/10 border-transparent",
      )}
    >
      <MSIcon
        name={item.icon}
        className={cn("shrink-0", nested ? "h-4 w-4" : "h-5 w-5")}
      />
      {item.label}
      {item.badge ? <item.badge /> : null}
    </Link>
  );
}

function NavGroup({
  item,
  pathname,
  onNavigate,
}: {
  item: NavItem;
  pathname: string;
  onNavigate?: () => void;
}) {
  const sectionActive =
    pathname === item.href || pathname.startsWith(item.href + "/");
  const [open, setOpen] = useState(sectionActive);
  // Keep the group open whenever the user is somewhere inside it.
  useEffect(() => {
    if (sectionActive) setOpen(true);
  }, [sectionActive]);

  return (
    <div>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className={cn(
          "flex w-full items-center gap-3 px-4 min-h-11 py-2.5 text-sm transition-colors border-l-2",
          sectionActive
            ? "text-white font-semibold border-[#94c11f] bg-white/5"
            : "text-white/75 hover:text-white hover:bg-white/10 border-transparent",
        )}
        aria-expanded={open}
      >
        <MSIcon name={item.icon} className="h-5 w-5 shrink-0" />
        <span className="flex-1 text-left">{item.label}</span>
        {/* Guruh ham belgi ko'rsatadi. Busiz bo'limni bola-menyuli qilish
            yonidagi qizil sanoqni jimgina yo'qotardi. */}
        {item.badge ? <item.badge /> : null}
        <MSIcon
          name={open ? "expand_less" : "expand_more"}
          className="h-4 w-4 shrink-0"
        />
      </button>
      {open && (
        <div className="pb-1">
          {item.children!.map((child) => (
            <NavLink
              key={child.href}
              item={child}
              pathname={pathname}
              onNavigate={onNavigate}
              nested
            />
          ))}
        </div>
      )}
    </div>
  );
}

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

      <nav className="flex-1 py-3 overflow-y-auto scroll-thin">
        {visibleNav.map((item) =>
          item.children && item.children.length > 0 ? (
            <NavGroup
              key={item.href}
              item={item}
              pathname={pathname}
              onNavigate={onNavigate}
            />
          ) : (
            <NavLink
              key={item.href}
              item={item}
              pathname={pathname}
              onNavigate={onNavigate}
            />
          ),
        )}
      </nav>

      <div className="border-t border-white/15 px-3 py-3">
        <p className="text-[11px] font-semibold leading-tight text-white/85">
          &quot;Raqamli Tarraqiyot - Suniy Intelekt&quot; MCHJ
        </p>
      </div>
    </div>
  );
}

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, logout, hydrate, setUser } = useAuthStore();
  // Impersonatsiya holati: `user.impersonator` — serverdan (/users/me),
  // `isImpersonating` — klientdagi saqlangan admin seansi. Ikkalasi ham
  // tekshiriladi: birinchisi reloaddan keyin ishonchli, ikkinchisi esa
  // qaytish uchun tokenlar borligini kafolatlaydi.
  const { isImpersonating, stop: stopImpersonation, stopping } =
    useImpersonation();
  const impersonator = user?.impersonator ?? null;
  const showImpersonationBar = !!impersonator && isImpersonating;

  // Proactively refresh the access token when returning to a backgrounded tab.
  useVisibilityRefresh();
  // Re-arm the proactive refresh timer / sync logout after reactive (axios)
  // refreshes so an expired token self-heals instead of stranding the user.
  useAuthSync();
  // Effective permission set (drives permission-managed menu items).
  const { data: permSet, isLoading: permsLoading } = usePermissions();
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
        const me = res.data as User;
        setUser(me);
        setAuthStatus("authed");
        // First-login Telegram gate (samaradorlik-qdt.2). Gating here rather
        // than in the login page covers every entry path — plain login, the
        // 2FA setup flow and the forced password change all land in (app).
        // Soft gate: the link screen has a "Keyinroq" escape, and the prompt
        // is suppressed for the rest of the browser session once dismissed,
        // so an unlinked user is never trapped in a redirect loop.
        // Dastlabki parol ham shu ekranga olib keladi: hisoblar hammaga bir
        // xil parol bilan yaratiladi, va uni o'zgartirishni so'raydigan
        // yagona joy — o'sha sahifadagi forma. Telegramini bog'lab bo'lgan,
        // lekin parolini o'zgartirmagan xodim aks holda u yerga hech qachon
        // tushmasdi.
        const needsPasswordChange = !me.password_changed_at;
        if (
          (me.telegram_linked === false || needsPasswordChange) &&
          window.location.pathname !== "/link-telegram" &&
          !isTelegramPromptDismissed()
        ) {
          router.replace("/link-telegram");
        }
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

  // Route guard: a module hidden from the sidebar is not reachable by typing
  // its URL either. Waits for the permission set to load — the hook returns an
  // empty placeholder while fetching, which would otherwise bounce every user
  // off their own page on each refresh.
  useEffect(() => {
    if (permsLoading || permSet.size === 0) return;
    const required = navKeyForPath(pathname);
    if (!required || permSet.has(required)) return;
    router.replace(firstPermittedHref(permSet) ?? "/dashboard");
  }, [pathname, permSet, permsLoading, router]);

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

  const isVisible = (item: NavItem): boolean => {
    // Sidebar visibility key — admin-managed per role, department and user.
    // Checked alongside the feature permission, not instead of it.
    if (item.navKey && !permSet.has(item.navKey)) return false;
    if (
      item.permissionAnyOf &&
      !item.permissionAnyOf.some((k) => permSet.has(k))
    )
      return false;
    if (item.permissionKey && !permSet.has(item.permissionKey)) return false;
    if (item.permission) return user ? item.permission(user) : false;
    if (!item.roles) return true;
    return !!user && item.roles.includes(user.role);
  };

  const visibleNav = NAV.filter(isVisible).map((item) =>
    item.children
      ? { ...item, children: item.children.filter(isVisible) }
      : item,
  );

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
            {showImpersonationBar && (
              <Button
                variant="outline"
                size="sm"
                onClick={stopImpersonation}
                disabled={stopping}
                className="hidden md:inline-flex h-8 gap-1.5 border-[#f5c518] bg-[#fff9e6] text-[#5c4800] hover:bg-[#fff3cc]"
              >
                <MSIcon name="switch_account" className="h-4 w-4" />
                {stopping ? "Tugatilmoqda..." : "Impersonatsiyani tugatish"}
              </Button>
            )}
            <NotificationBell />
            {user && (
              <div className="flex items-center gap-2 md:gap-3 pl-2 md:pl-3 md:border-l border-[#e6e6e6]">
                <Link
                  href="/profile"
                  prefetch={false}
                  className="flex items-center gap-2 md:gap-3 hover:opacity-80"
                  aria-label="Mening profilim"
                >
                  <div className="w-8 h-8 rounded-full bg-[#154273] text-white flex items-center justify-center text-xs font-bold shrink-0 overflow-hidden">
                    {user.avatar_url ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={user.avatar_url}
                        alt=""
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      user.full_name[0]
                    )}
                  </div>
                  <div className="hidden sm:block leading-tight min-w-0">
                    <p className="text-xs font-semibold text-[#0a0a0a] truncate max-w-[160px]">
                      {user.full_name}
                    </p>
                    <p className="text-[10px] uppercase tracking-wider text-[#535353] truncate">
                      {user.role}
                    </p>
                  </div>
                </Link>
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

        {showImpersonationBar && (
          <div
            role="status"
            className="flex items-center gap-2 border-b border-[#f5c518] bg-[#fff9e6] px-4 py-2 text-xs text-[#5c4800]"
          >
            <MSIcon name="warning" className="h-4 w-4 shrink-0" />
            <p className="min-w-0 flex-1 truncate">
              <span className="font-semibold">{user?.full_name}</span> hisobida
              ishlayapsiz — impersonatsiya:{" "}
              <span className="font-semibold">{impersonator?.full_name}</span>.
              Har bir amal audit jurnaliga yoziladi.
            </p>
            <Button
              variant="ghost"
              size="sm"
              onClick={stopImpersonation}
              disabled={stopping}
              className="h-7 shrink-0 px-2 text-[#5c4800] hover:bg-[#fff3cc] md:hidden"
            >
              {stopping ? "..." : "Tugatish"}
            </Button>
          </div>
        )}

        <main className="flex-1 overflow-x-hidden overflow-y-auto scroll-thin">{children}</main>
      </div>

      {/* Suzuvchi ＋ tugmasi bu yerdan OLIB TASHLANDI.

          Topshiriq qo'shish tugmasi endi FAQAT Dashboardda, "Boshqaruv
          paneli" sarlavhasi yonida turadi — `VoiceTaskButton` ichidagi
          `<AssistantDock variant="inline" />`. Har bir sahifada suzib
          yurishi keraksiz edi.

          Yon ta'siri sifatida `AssistantDock` endi butun ilovada BITTA
          joyda ulanadi, ya'ni ikkita nusxa o'rtasidagi `dockClaimed`
          bandligi hech qachon ishlamaydi.

          `AssistantDock` komponenti o'chirilmadi — kerak bo'lsa shu yerga
          bitta qator bilan qaytariladi. */}
    </div>
  );
}
