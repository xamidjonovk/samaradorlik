import { useEffect, useRef, useState } from "react";
import { AppState, type AppStateStatus, Pressable, Text, View } from "react-native";
import { router } from "expo-router";
import { authenticate } from "../lib/biometric";
import { useAuthStore } from "../store/authStore";
import { t } from "../i18n";

const LOCK_THRESHOLD_MS = 30_000;
const MAX_UNLOCK_FAILS = 3;

export function BiometricGate({ children }: { children: React.ReactNode }) {
  const locked = useAuthStore((s) => s.locked);
  const biometricEnabled = useAuthStore((s) => s.biometricEnabled);
  const user = useAuthStore((s) => s.user);
  const fails = useAuthStore((s) => s.unlockFailCount);
  const lock = useAuthStore((s) => s.lock);
  const unlock = useAuthStore((s) => s.unlock);
  const incUnlockFail = useAuthStore((s) => s.incUnlockFail);
  const logout = useAuthStore((s) => s.logout);

  const appState = useRef<AppStateStatus>(AppState.currentState);
  const backgroundedAt = useRef<number | null>(null);
  const authInProgress = useRef(false);
  const [covered, setCovered] = useState(false);

  useEffect(() => {
    const sub = AppState.addEventListener("change", (next: AppStateStatus) => {
      const prev = appState.current;
      appState.current = next;

      if (next === "active") {
        const bgAt = backgroundedAt.current;
        backgroundedAt.current = null;
        setCovered(false);
        if (
          useAuthStore.getState().biometricEnabled &&
          useAuthStore.getState().user &&
          bgAt !== null &&
          Date.now() - bgAt >= LOCK_THRESHOLD_MS
        ) {
          lock();
        }
        if (useAuthStore.getState().locked) {
          tryUnlock();
        }
      } else if (prev === "active" && (next === "background" || next === "inactive")) {
        backgroundedAt.current = Date.now();
        setCovered(true);
      }
    });
    return () => sub.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function tryUnlock() {
    if (authInProgress.current) return;
    if (!useAuthStore.getState().locked) return;
    authInProgress.current = true;
    try {
      const ok = await authenticate(t("auth.biometric.unlockPrompt"));
      if (ok) {
        unlock();
        return;
      }
      const fails = incUnlockFail();
      if (fails >= MAX_UNLOCK_FAILS) {
        await logout();
        router.replace("/login");
      }
    } finally {
      authInProgress.current = false;
    }
  }

  if (covered && user) {
    return <CoverScreen />;
  }

  if (!biometricEnabled || !user || !locked) return <>{children}</>;

  const remaining = Math.max(0, MAX_UNLOCK_FAILS - fails);

  return (
    <View className="flex-1 items-center justify-center bg-white px-6">
      <Text className="text-4xl mb-4">🔒</Text>
      <Text className="text-lg font-semibold text-slate-900 mb-2">
        {t("auth.biometric.lockedTitle")}
      </Text>
      <Text className="text-sm text-slate-500 text-center mb-6">
        {t("auth.biometric.lockedMessage")}
      </Text>
      {fails > 0 && (
        <Text className="text-xs text-rose-600 text-center mb-4">
          {t("auth.biometric.failsCounter", { fails, max: MAX_UNLOCK_FAILS })}
          {remaining > 0 ? t("auth.biometric.failsRemaining", { remaining }) : ""}
        </Text>
      )}
      <Pressable
        onPress={tryUnlock}
        className="bg-slate-900 h-12 px-6 rounded-lg items-center justify-center active:opacity-80"
      >
        <Text className="text-white font-semibold">{t("common.confirm")}</Text>
      </Pressable>
    </View>
  );
}

function CoverScreen() {
  return (
    <View className="flex-1 items-center justify-center bg-slate-900">
      <Text className="text-5xl mb-3">🔒</Text>
      <Text className="text-white text-base font-semibold">{t("app.name")}</Text>
    </View>
  );
}
