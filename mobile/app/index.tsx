import { useEffect, useState } from "react";
import { Alert, Pressable, Switch, Text, View } from "react-native";
import { router } from "expo-router";
import { useAuthStore } from "../src/store/authStore";
import { isBiometricAvailable } from "../src/lib/biometric";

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
        "Biometrika mavjud emas",
        "Qurilmangizda biometrik autentifikatsiya sozlanmagan.",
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

  return (
    <View className="flex-1 bg-white px-6 pt-6">
      <Text className="text-2xl font-bold text-slate-900">Salom, {user.full_name}</Text>
      <Text className="text-sm text-slate-500 mt-1">{user.email}</Text>
      <Text className="text-xs text-slate-400 mt-1">Rol: {user.role}</Text>

      <Pressable
        onPress={() => router.push("/tasks")}
        className="mt-8 h-12 rounded-lg items-center justify-center bg-slate-900 active:opacity-80"
      >
        <Text className="text-white font-semibold">Topshiriqlar</Text>
      </Pressable>

      <View className="mt-8 border-t border-slate-200 pt-4">
        <View className="flex-row items-center justify-between py-3">
          <View className="flex-1 pr-4">
            <Text className="text-base text-slate-900">Biometrik qulf</Text>
            <Text className="text-xs text-slate-500 mt-0.5">
              Ilova fonda bo'lganda biometrik tasdiqlash talab qilinadi
            </Text>
          </View>
          <Switch value={biometricEnabled} onValueChange={onToggleBiometric} />
        </View>
      </View>

      <Pressable
        onPress={onLogout}
        className="mt-8 h-12 rounded-lg items-center justify-center border border-slate-300 active:opacity-80"
      >
        <Text className="text-slate-900 font-semibold">Chiqish</Text>
      </Pressable>
    </View>
  );
}
