import { useEffect, useState } from "react";
import { Alert, Pressable, ScrollView, Switch, Text, View } from "react-native";
import { router } from "expo-router";
import { useAuthStore } from "../src/store/authStore";
import type { Role } from "@hokimiyat/shared/types";
import { isBiometricAvailable } from "../src/lib/biometric";
import { t } from "../src/i18n";

const REPORTS_ROLES: Role[] = ["super_admin", "rahbar", "bolim_boshlighi", "kuzatuvchi"];

export default function HomeScreen() {
  const user = useAuthStore((s) => s.user);
  const biometricEnabled = useAuthStore((s) => s.biometricEnabled);
  const setBiometric = useAuthStore((s) => s.setBiometric);
  const logout = useAuthStore((s) => s.logout);

  const [hasHardware, setHasHardware] = useState(false);

  useEffect(() => {
    isBiometricAvailable().then(setHasHardware);
  }, []);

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

  return (
    <ScrollView
      className="flex-1 bg-slate-50"
      contentContainerClassName="pb-8"
    >
      <View className="bg-white px-5 pt-6 pb-5 border-b border-slate-200">
        <View className="flex-row items-center gap-3">
          <View className="w-12 h-12 rounded-full bg-indigo-600 items-center justify-center">
            <Text className="text-base font-bold text-white">{initials}</Text>
          </View>
          <View className="flex-1">
            <Text className="text-[11px] uppercase tracking-wide text-slate-500">
              {user.role}
            </Text>
            <Text
              className="text-lg font-semibold text-slate-900"
              numberOfLines={1}
            >
              {user.full_name}
            </Text>
            <Text className="text-xs text-slate-500" numberOfLines={1}>
              {user.email}
            </Text>
          </View>
        </View>
      </View>

      <View className="px-4 pt-4 gap-2">
        <Text className="text-[11px] uppercase tracking-wide text-slate-500 px-1">
          {t("home.workspace")}
        </Text>
        <Pressable
          onPress={() => router.push("/tasks")}
          className="rounded-xl bg-white border border-slate-200 p-4 active:bg-slate-50"
        >
          <Text className="text-base font-semibold text-slate-900">
            {t("home.tasksCard")}
          </Text>
          <Text className="text-xs text-slate-500 mt-0.5">
            {t("home.tasksHint")}
          </Text>
        </Pressable>
        <Pressable
          onPress={() => router.push("/calendar")}
          className="rounded-xl bg-white border border-slate-200 p-4 active:bg-slate-50"
        >
          <Text className="text-base font-semibold text-slate-900">
            {t("home.calendarCard")}
          </Text>
          <Text className="text-xs text-slate-500 mt-0.5">
            {t("home.calendarHint")}
          </Text>
        </Pressable>
        <Pressable
          onPress={() => router.push("/dashboard")}
          className="rounded-xl bg-white border border-slate-200 p-4 active:bg-slate-50"
        >
          <Text className="text-base font-semibold text-slate-900">
            {t("home.dashboardCard")}
          </Text>
          <Text className="text-xs text-slate-500 mt-0.5">
            {t("home.dashboardHint")}
          </Text>
        </Pressable>
        <Pressable
          onPress={() => router.push("/kanban")}
          className="rounded-xl bg-white border border-slate-200 p-4 active:bg-slate-50"
        >
          <Text className="text-base font-semibold text-slate-900">
            {t("home.kanbanCard")}
          </Text>
          <Text className="text-xs text-slate-500 mt-0.5">
            {t("home.kanbanHint")}
          </Text>
        </Pressable>
        {REPORTS_ROLES.includes(user.role) ? (
          <Pressable
            onPress={() => router.push("/reports")}
            className="rounded-xl bg-white border border-slate-200 p-4 active:bg-slate-50"
          >
            <Text className="text-base font-semibold text-slate-900">
              {t("home.reportsCard")}
            </Text>
            <Text className="text-xs text-slate-500 mt-0.5">
              {t("home.reportsHint")}
            </Text>
          </Pressable>
        ) : null}
      </View>

      <View className="px-4 pt-6 gap-2">
        <Text className="text-[11px] uppercase tracking-wide text-slate-500 px-1">
          {t("home.settings")}
        </Text>
        <View className="rounded-xl bg-white border border-slate-200">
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

      <View className="px-4 pt-6">
        <Pressable
          onPress={onLogout}
          className="h-12 rounded-xl items-center justify-center border border-slate-200 bg-white active:bg-slate-50"
        >
          <Text className="text-sm font-semibold text-rose-600">{t("home.logout")}</Text>
        </Pressable>
      </View>
    </ScrollView>
  );
}
