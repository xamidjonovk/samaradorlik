import "../global.css";

import { useEffect, useState } from "react";
import { Stack, router, useSegments } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { ActivityIndicator, View } from "react-native";
import { useIsRestoring } from "@tanstack/react-query";
import { Providers } from "../src/providers/Providers";
import { BiometricGate } from "../src/providers/BiometricGate";
import { primeTokenCache } from "../src/lib/storage";
import { useAuthStore } from "../src/store/authStore";

function AuthGuard({ children }: { children: React.ReactNode }) {
  const [ready, setReady] = useState(false);
  const hydrate = useAuthStore((s) => s.hydrate);
  const user = useAuthStore((s) => s.user);
  const hydrated = useAuthStore((s) => s.hydrated);
  const segments = useSegments();
  const isRestoringQueryCache = useIsRestoring();

  useEffect(() => {
    (async () => {
      await primeTokenCache();
      hydrate();
      setReady(true);
    })();
  }, [hydrate]);

  useEffect(() => {
    if (!ready || !hydrated) return;
    const route = segments[0] ?? "";
    const onAuthScreen = route === "login" || route === "setup-2fa";
    if (!user && !onAuthScreen) router.replace("/login");
    else if (user && onAuthScreen) router.replace("/");
  }, [ready, hydrated, user, segments]);

  if (!ready || isRestoringQueryCache) {
    return (
      <View className="flex-1 items-center justify-center bg-white">
        <ActivityIndicator size="large" />
      </View>
    );
  }

  return <>{children}</>;
}

export default function RootLayout() {
  return (
    <Providers>
      <StatusBar style="auto" />
      <AuthGuard>
        <BiometricGate>
          <Stack
            screenOptions={{
              headerStyle: { backgroundColor: "#ffffff" },
              headerTintColor: "#0f172a",
            }}
          >
            <Stack.Screen name="index" options={{ title: "Bosh sahifa" }} />
            <Stack.Screen name="login" options={{ headerShown: false }} />
            <Stack.Screen
              name="setup-2fa"
              options={{ title: "2FA sozlash", headerBackVisible: false }}
            />
            <Stack.Screen name="tasks/index" options={{ title: "Topshiriqlar" }} />
            <Stack.Screen name="tasks/[id]" options={{ title: "Topshiriq" }} />
          </Stack>
        </BiometricGate>
      </AuthGuard>
    </Providers>
  );
}
