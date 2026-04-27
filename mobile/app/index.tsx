import { useEffect, useMemo, useState } from "react";
import { Alert, Pressable, ScrollView, Switch, Text, View } from "react-native";
import { router } from "expo-router";
import { useQuery } from "@tanstack/react-query";
import Svg, { Path } from "react-native-svg";
import type { Role, Task } from "@hokimiyat/shared/types";
import { useAuthStore } from "../src/store/authStore";
import { isBiometricAvailable } from "../src/lib/biometric";
import { notificationsApi, tasksApi } from "../src/lib/api";
import { t } from "../src/i18n";

const REPORTS_ROLES: Role[] = ["super_admin", "rahbar", "bolim_boshlighi", "kuzatuvchi"];

interface TasksResponse {
  total: number;
  items: Task[];
}

export default function HomeScreen() {
  const user = useAuthStore((s) => s.user);
  const biometricEnabled = useAuthStore((s) => s.biometricEnabled);
  const setBiometric = useAuthStore((s) => s.setBiometric);
  const logout = useAuthStore((s) => s.logout);

  const [hasHardware, setHasHardware] = useState(false);

  useEffect(() => {
    isBiometricAvailable().then(setHasHardware);
  }, []);

  const { data: tasksData } = useQuery({
    queryKey: ["tasks", "home-summary"],
    queryFn: () =>
      tasksApi
        .list({ page: 1, page_size: 100 })
        .then((r) => r.data as TasksResponse),
    enabled: !!user,
    staleTime: 60_000,
  });

  const { data: notifData } = useQuery({
    queryKey: ["notifications", "home-unread"],
    queryFn: () =>
      notificationsApi
        .list({ page: 1, page_size: 1 })
        .then((r) => r.data as { unread: number }),
    enabled: !!user,
    staleTime: 30_000,
  });
  const unread = notifData?.unread ?? 0;

  const summary = useMemo(() => {
    const items = tasksData?.items ?? [];
    const open = items.filter((t) => t.status !== "done" && t.status !== "archived");
    const now = Date.now();
    const dueSoon = open.filter((t) => {
      if (!t.deadline) return false;
      const dt = new Date(t.deadline).getTime();
      return dt - now < 1000 * 60 * 60 * 24 * 2;
    });
    const overdue = open.filter(
      (t) =>
        t.status === "overdue" ||
        (t.deadline && new Date(t.deadline).getTime() < now),
    );
    return {
      open: open.length,
      dueSoon: dueSoon.length,
      overdue: overdue.length,
    };
  }, [tasksData]);

  async function onToggleBiometric(next: boolean) {
    if (next && !hasHardware) {
      Alert.alert(
        t("auth.biometric.unavailableTitle"),
        t("auth.biometric.unavailableMessage"),
      );
      return;
    }
    await setBiometric(next);
  }

  async function onLogout() {
    await logout();
    router.replace("/login");
  }

  if (!user) return null;

  const initials = user.full_name
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0])
    .join("")
    .toUpperCase();

  const greeting = greetingFor(new Date());

  return (
    <ScrollView
      className="flex-1 bg-slate-50"
      contentContainerClassName="pb-32"
    >
      <View className="px-4 pt-4">
        <View className="rounded-3xl bg-slate-900 p-5">
          <View className="flex-row items-center gap-3">
            <View className="w-12 h-12 rounded-full bg-indigo-500 items-center justify-center">
              <Text className="text-base font-bold text-white">{initials}</Text>
            </View>
            <View className="flex-1">
              <Text className="text-[11px] uppercase tracking-wide text-indigo-300">
                {t(`role.${user.role}`)}
              </Text>
              <Text
                className="text-base font-semibold text-white"
                numberOfLines={1}
              >
                {user.full_name}
              </Text>
            </View>
            <Pressable
              onPress={() => router.push("/notifications")}
              accessibilityRole="button"
              accessibilityLabel={t("home.notificationsAria")}
              className="relative w-10 h-10 rounded-2xl bg-slate-800/80 items-center justify-center active:bg-slate-700"
            >
              <BellIcon color="#e2e8f0" size={20} />
              {unread > 0 ? (
                <View className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-rose-500 items-center justify-center border-2 border-slate-900">
                  <Text className="text-[10px] font-bold text-white">
                    {unread > 99 ? "99+" : unread}
                  </Text>
                </View>
              ) : null}
            </Pressable>
          </View>

          <Text className="mt-5 text-2xl font-semibold text-white">
            {t(greeting, { name: user.full_name.split(/\s+/)[0] ?? "" })}
          </Text>
          <Text className="text-sm text-slate-300 mt-1">
            {t("home.heroHint", { count: summary.open })}
          </Text>

          <View className="flex-row gap-3 mt-5">
            <HeroStat
              value={summary.open}
              label={t("home.statOpen")}
              tone="indigo"
            />
            <HeroStat
              value={summary.dueSoon}
              label={t("home.statDueSoon")}
              tone="amber"
            />
            <HeroStat
              value={summary.overdue}
              label={t("home.statOverdue")}
              tone="rose"
            />
          </View>
        </View>
      </View>

      <View className="px-4 pt-6">
        <Text className="text-[11px] uppercase tracking-wide text-slate-500 px-1 mb-2">
          {t("home.workspace")}
        </Text>
        <View className="flex-row flex-wrap gap-3">
          <NavTile
            title={t("home.tasksCard")}
            hint={t("home.tasksHint")}
            tone="bg-indigo-100"
            onPress={() => router.push("/tasks")}
          />
          <NavTile
            title={t("home.calendarCard")}
            hint={t("home.calendarHint")}
            tone="bg-emerald-100"
            onPress={() => router.push("/calendar")}
          />
          <NavTile
            title={t("home.kanbanCard")}
            hint={t("home.kanbanHint")}
            tone="bg-amber-100"
            onPress={() => router.push("/kanban")}
          />
          {REPORTS_ROLES.includes(user.role) ? (
            <NavTile
              title={t("home.dashboardCard")}
              hint={t("home.dashboardHint")}
              tone="bg-sky-100"
              onPress={() => router.push("/dashboard")}
            />
          ) : null}
          {REPORTS_ROLES.includes(user.role) ? (
            <NavTile
              title={t("home.reportsCard")}
              hint={t("home.reportsHint")}
              tone="bg-rose-100"
              onPress={() => router.push("/reports")}
            />
          ) : null}
        </View>
      </View>

      <View className="px-4 pt-6 gap-2">
        <Text className="text-[11px] uppercase tracking-wide text-slate-500 px-1">
          {t("home.settings")}
        </Text>
        <View className="rounded-2xl bg-white border border-slate-200">
          <View className="flex-row items-center px-4 py-3">
            <View className="flex-1 pr-3">
              <Text className="text-sm font-medium text-slate-900">
                {t("home.biometricToggle")}
              </Text>
              <Text className="text-xs text-slate-500 mt-0.5">
                {t("home.biometricHint")}
              </Text>
            </View>
            <Switch value={biometricEnabled} onValueChange={onToggleBiometric} />
          </View>
        </View>
      </View>

      <View className="px-4 pt-4">
        <Pressable
          onPress={onLogout}
          className="h-12 rounded-2xl items-center justify-center border border-slate-200 bg-white active:bg-slate-50"
        >
          <Text className="text-sm font-semibold text-rose-600">{t("home.logout")}</Text>
        </Pressable>
      </View>
    </ScrollView>
  );
}

function HeroStat({
  value,
  label,
  tone,
}: {
  value: number;
  label: string;
  tone: "indigo" | "amber" | "rose";
}) {
  const accent =
    tone === "indigo"
      ? "text-indigo-300"
      : tone === "amber"
        ? "text-amber-300"
        : "text-rose-300";
  return (
    <View className="flex-1 rounded-2xl bg-slate-800/80 px-3 py-3">
      <Text className={`text-2xl font-bold ${accent}`}>{value}</Text>
      <Text className="text-[11px] text-slate-300 mt-0.5">{label}</Text>
    </View>
  );
}

function NavTile({
  title,
  hint,
  tone,
  onPress,
}: {
  title: string;
  hint: string;
  tone: string;
  onPress: () => void;
}) {
  return (
    <Pressable
      onPress={onPress}
      className="basis-[48%] grow rounded-2xl bg-white border border-slate-200 p-4 active:bg-slate-50"
    >
      <View className={`w-9 h-9 rounded-xl ${tone} mb-3`} />
      <Text className="text-[15px] font-semibold text-slate-900">{title}</Text>
      <Text className="text-xs text-slate-500 mt-0.5" numberOfLines={2}>
        {hint}
      </Text>
    </Pressable>
  );
}

function greetingFor(now: Date): "home.greetingMorning" | "home.greetingDay" | "home.greetingEvening" {
  const h = now.getHours();
  if (h < 12) return "home.greetingMorning";
  if (h < 18) return "home.greetingDay";
  return "home.greetingEvening";
}

function BellIcon({ color, size = 20 }: { color: string; size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Path
        d="M6 8a6 6 0 1 1 12 0c0 4 1.5 5.5 2 6.5H4c.5-1 2-2.5 2-6.5Zm4 9a2 2 0 0 0 4 0"
        stroke={color}
        strokeWidth={1.8}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Svg>
  );
}
