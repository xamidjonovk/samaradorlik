import "../global.css";

import { useEffect, useState } from "react";
import { Stack, router, useSegments } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { ActivityIndicator, Text, View } from "react-native";
import { GestureHandlerRootView } from "react-native-gesture-handler";
import { SafeAreaProvider } from "react-native-safe-area-context";
import * as SplashScreen from "expo-splash-screen";
import { useIsRestoring } from "@tanstack/react-query";
import { Providers } from "../src/providers/Providers";
import { BiometricGate } from "../src/providers/BiometricGate";
import { FloatingTabBar } from "../src/components/FloatingTabBar";
import { ScreenErrorBoundary } from "../src/components/ScreenStatus";
import { primeTokenCache } from "../src/lib/storage";
import { useAuthStore } from "../src/store/authStore";
import { initLocale, t } from "../src/i18n";
import { initSentry } from "../src/lib/sentry";

initSentry();

// Keep native splash visible until auth + query cache are restored.
SplashScreen.preventAutoHideAsync().catch(() => {
  // noop — already hidden or unsupported on web
});

function AuthGuard({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const hydrate = useAuthStore((s) => s.hydrate);
  const user = useAuthStore((s) => s.user);
  const hydrated = useAuthStore((s) => s.hydrated);
  const segments = useSegments();
  const isRestoringQueryCache = useIsRestoring();

  useEffect(() => {
    let cancelled = false;
    // Hard timeout: if SecureStore / locale init hangs on first cold start,
    // unblock boot anyway so splash hides and app reaches login.
    const fallback = setTimeout(() => {
      if (!cancelled) {
        try {
          hydrate();
        } catch {}
        setReady(true);
      }
    }, 4000);
    (async () => {
      try {
        await Promise.all([primeTokenCache(), initLocale()]);
      } catch {
        // SecureStore / locale init may fail on first install — proceed.
      }
      if (cancelled) return;
      try {
        hydrate();
      } catch {}
      setReady(true);
      clearTimeout(fallback);
    })();
    return () => {
      cancelled = true;
      clearTimeout(fallback);
    };
  }, [hydrate]);

  useEffect(() => {
    if (!ready || !hydrated) return;
    const route = segments[0] ?? "";
    const onAuthScreen = route === "login" || route === "setup-2fa";
    if (!user && !onAuthScreen) router.replace("/login");
    else if (user && onAuthScreen) router.replace("/");
  }, [ready, hydrated, user, segments]);

  const booted = ready && hydrated && !isRestoringQueryCache;

  useEffect(() => {
    if (booted) {
      SplashScreen.hideAsync().catch(() => {});
      return;
    }
    // Safety net: hide native splash after 6s regardless so a stuck boot
    // shows the JS fallback (slate-900) instead of an indefinite white window.
    const timer = setTimeout(() => {
      SplashScreen.hideAsync().catch(() => {});
    }, 6000);
    return () => clearTimeout(timer);
  }, [booted]);

  if (!booted) {
    // JS fallback splash — matches app.json backgroundColor so there's no
    // flash between native splash hide and first content render.
    return (
      <View className="flex-1 items-center justify-center bg-slate-900">
        <Text className="text-white text-2xl font-bold mb-2">{t("app.name")}</Text>
        <Text className="text-slate-400 text-xs mb-6">{t("app.tagline")}</Text>
        <ActivityIndicator size="large" color="#94a3b8" />
      </View>
    );
  }

  return <>{children}</>;
}

export default function RootLayout() {
  return (
    <GestureHandlerRootView style={{ flex: 1 }}>
      <SafeAreaProvider>
        <Providers>
          <StatusBar style="auto" />
          <AuthGuard>
            <BiometricGate>
              <View style={{ flex: 1 }}>
                <ScreenErrorBoundary>
                  <Stack
                    screenOptions={{
                      headerStyle: { backgroundColor: "#ffffff" },
                      headerTintColor: "#0f172a",
                    }}
                  >
                    <Stack.Screen name="index" options={{ title: t("nav.home") }} />
                    <Stack.Screen name="login" options={{ headerShown: false }} />
                    <Stack.Screen
                      name="setup-2fa"
                      options={{ title: t("nav.setup2fa"), headerBackVisible: false }}
                    />
                    <Stack.Screen name="tasks/index" options={{ title: t("nav.tasks") }} />
                    <Stack.Screen name="tasks/new" options={{ title: t("nav.taskNew") }} />
                    <Stack.Screen name="tasks/[id]" options={{ title: t("nav.task") }} />
                    <Stack.Screen name="calendar" options={{ title: t("nav.calendar") }} />
                    <Stack.Screen name="dashboard" options={{ title: t("nav.dashboard") }} />
                    <Stack.Screen name="kanban" options={{ title: t("nav.kanban") }} />
                    <Stack.Screen name="reports" options={{ title: t("nav.reports") }} />
                    <Stack.Screen
                      name="notifications"
                      options={{ title: t("nav.notifications") }}
                    />
                  </Stack>
                </ScreenErrorBoundary>
                <FloatingTabBar />
              </View>
            </BiometricGate>
          </AuthGuard>
        </Providers>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}
