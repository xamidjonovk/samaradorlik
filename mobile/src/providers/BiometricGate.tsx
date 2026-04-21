import { useEffect, useRef } from "react";
import { AppState, type AppStateStatus, Pressable, Text, View } from "react-native";
import { authenticate } from "../lib/biometric";
import { useAuthStore } from "../store/authStore";

export function BiometricGate({ children }: { children: React.ReactNode }) {
  const locked = useAuthStore((s) => s.locked);
  const biometricEnabled = useAuthStore((s) => s.biometricEnabled);
  const user = useAuthStore((s) => s.user);
  const lock = useAuthStore((s) => s.lock);
  const unlock = useAuthStore((s) => s.unlock);
  const appState = useRef(AppState.currentState);

  useEffect(() => {
    const sub = AppState.addEventListener("change", (next: AppStateStatus) => {
      const prev = appState.current;
      appState.current = next;
      if (prev !== "active" && next === "active") {
        tryUnlock();
      } else if (next.match(/inactive|background/)) {
        lock();
      }
    });
    return () => sub.remove();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function tryUnlock() {
    if (!useAuthStore.getState().locked) return;
    const ok = await authenticate("Ilovaga kirish uchun tasdiqlang");
    if (ok) unlock();
  }

  if (!biometricEnabled || !user || !locked) return <>{children}</>;

  return (
    <View className="flex-1 items-center justify-center bg-white px-6">
      <Text className="text-4xl mb-4">🔒</Text>
      <Text className="text-lg font-semibold text-slate-900 mb-2">
        Ilova bloklangan
      </Text>
      <Text className="text-sm text-slate-500 text-center mb-6">
        Davom etish uchun biometrik tasdiqlashdan o'ting
      </Text>
      <Pressable
        onPress={tryUnlock}
        className="bg-slate-900 h-12 px-6 rounded-lg items-center justify-center active:opacity-80"
      >
        <Text className="text-white font-semibold">Tasdiqlash</Text>
      </Pressable>
    </View>
  );
}
