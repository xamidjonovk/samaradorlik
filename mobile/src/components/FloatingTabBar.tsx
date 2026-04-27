import { Pressable, Text, View } from "react-native";
import { router, usePathname } from "expo-router";
import Svg, { Path } from "react-native-svg";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { t } from "../i18n";
import { useAuthStore } from "../store/authStore";

const TASK_CREATE_ROLES = new Set(["super_admin", "rahbar", "bolim_boshlighi"]);

type IconProps = { color: string; size?: number };

function HomeIcon({ color, size = 22 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M3 11.5 12 4l9 7.5V20a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1v-8.5Z"
        stroke={color}
        strokeWidth={1.8}
        strokeLinejoin="round"
      />
    </Svg>
  );
}

function ListIcon({ color, size = 22 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01"
        stroke={color}
        strokeWidth={1.8}
        strokeLinecap="round"
      />
    </Svg>
  );
}

function CalendarIcon({ color, size = 22 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M4 7a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7Zm0 4h16M8 3v4m8-4v4"
        stroke={color}
        strokeWidth={1.8}
        strokeLinecap="round"
      />
    </Svg>
  );
}

function ChartIcon({ color, size = 22 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M4 20V10m6 10V4m6 16v-7m6 7v-4M3 20.5h18"
        stroke={color}
        strokeWidth={1.8}
        strokeLinecap="round"
      />
    </Svg>
  );
}

function BoardIcon({ color, size = 26 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M5 5h5v14H5zM14 5h5v9h-5z"
        stroke={color}
        strokeWidth={2}
        strokeLinejoin="round"
      />
    </Svg>
  );
}

function PlusIcon({ color, size = 28 }: IconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M12 5v14M5 12h14"
        stroke={color}
        strokeWidth={2.4}
        strokeLinecap="round"
      />
    </Svg>
  );
}

const HIDDEN_PATTERNS: RegExp[] = [
  /^\/login$/,
  /^\/setup-2fa$/,
  /^\/tasks\/new$/,
  /^\/tasks\/[^/]+$/, // task detail
];

export function shouldShowTabBar(pathname: string): boolean {
  return !HIDDEN_PATTERNS.some((re) => re.test(pathname));
}

type TabKey = "home" | "tasks" | "calendar" | "dashboard";

interface Tab {
  key: TabKey;
  label: string;
  icon: (p: IconProps) => JSX.Element;
  href: `/${string}`;
  match: (path: string) => boolean;
}

function buildTabs(): Tab[] {
  return [
    {
      key: "home",
      label: t("nav.home"),
      icon: HomeIcon,
      href: "/",
      match: (p) => p === "/" || p === "",
    },
    {
      key: "tasks",
      label: t("nav.tasks"),
      icon: ListIcon,
      href: "/tasks",
      match: (p) => p === "/tasks" || p.startsWith("/tasks?"),
    },
    {
      key: "calendar",
      label: t("nav.calendar"),
      icon: CalendarIcon,
      href: "/calendar",
      match: (p) => p.startsWith("/calendar"),
    },
    {
      key: "dashboard",
      label: t("nav.dashboard"),
      icon: ChartIcon,
      href: "/dashboard",
      match: (p) => p.startsWith("/dashboard"),
    },
  ];
}

export function FloatingTabBar() {
  const pathname = usePathname();
  const insets = useSafeAreaInsets();
  const userRole = useAuthStore((s) => s.user?.role);

  if (!shouldShowTabBar(pathname)) return null;

  const canCreateTask = !!userRole && TASK_CREATE_ROLES.has(userRole);
  const tabs = buildTabs();
  const left = tabs.slice(0, 2);
  const right = tabs.slice(2);

  const bottom = Math.max(insets.bottom, 12);

  return (
    <View
      pointerEvents="box-none"
      className="absolute left-0 right-0"
      style={{ bottom }}
    >
      <View className="mx-4 flex-row items-center rounded-3xl bg-slate-900 px-2 py-2 shadow-lg shadow-black/30">
        {left.map((tab) => (
          <TabButton key={tab.key} tab={tab} active={tab.match(pathname)} />
        ))}
        <View className="flex-1 items-center">
          {canCreateTask ? (
            <Pressable
              onPress={() => router.push("/tasks/new")}
              className="-mt-7 h-14 w-14 rounded-full bg-indigo-500 items-center justify-center shadow-lg shadow-indigo-900/40 active:bg-indigo-600"
              accessibilityRole="button"
              accessibilityLabel={t("nav.taskNew")}
            >
              <PlusIcon color="#ffffff" />
            </Pressable>
          ) : (
            <Pressable
              onPress={() => router.push("/kanban")}
              className="-mt-7 h-14 w-14 rounded-full bg-indigo-500 items-center justify-center shadow-lg shadow-indigo-900/40 active:bg-indigo-600"
              accessibilityRole="button"
              accessibilityLabel={t("nav.quickAction")}
            >
              <BoardIcon color="#ffffff" />
            </Pressable>
          )}
        </View>
        {right.map((tab) => (
          <TabButton key={tab.key} tab={tab} active={tab.match(pathname)} />
        ))}
      </View>
    </View>
  );
}

function TabButton({ tab, active }: { tab: Tab; active: boolean }) {
  const Icon = tab.icon;
  const fg = active ? "#0f172a" : "#cbd5e1";
  return (
    <Pressable
      onPress={() => {
        if (active) return;
        router.replace(tab.href);
      }}
      className={`flex-1 flex-row items-center justify-center gap-1.5 h-11 rounded-full ${
        active ? "bg-white" : ""
      }`}
      accessibilityRole="button"
      accessibilityState={{ selected: active }}
    >
      <Icon color={fg} />
      {active ? (
        <Text className="text-[12px] font-semibold text-slate-900">{tab.label}</Text>
      ) : null}
    </Pressable>
  );
}
