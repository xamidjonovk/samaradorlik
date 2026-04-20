import { Text, View } from "react-native";
import type { Role } from "@hokimiyat/shared";

export default function HelloScreen() {
  const role: Role = "xodim";

  return (
    <View className="flex-1 items-center justify-center bg-white px-6">
      <Text className="text-3xl font-bold text-slate-900">Hokimiyat</Text>
      <Text className="mt-2 text-base text-slate-600">
        Expo + expo-router + NativeWind
      </Text>
      <Text className="mt-4 text-sm text-slate-500">
        @shared role import: {role}
      </Text>
    </View>
  );
}
