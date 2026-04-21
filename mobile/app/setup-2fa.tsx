import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
} from "react-native";
import { router } from "expo-router";
import QRCode from "react-native-qrcode-svg";
import type { TokenResponse } from "@hokimiyat/shared/types";
import { authApi } from "../src/lib/api";
import { setTokens } from "../src/lib/storage";
import { useAuthStore } from "../src/store/authStore";
import { useBootstrapStore } from "../src/store/bootstrapStore";

export default function Setup2FAScreen() {
  const setUser = useAuthStore((s) => s.setUser);
  const bootstrapToken = useBootstrapStore((s) => s.token);
  const clearBootstrap = useBootstrapStore((s) => s.setToken);

  const [qrUri, setQrUri] = useState<string | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!bootstrapToken) {
      router.replace("/login");
      return;
    }
    authApi
      .setup2fa(bootstrapToken)
      .then((res) => {
        setQrUri(res.data.qr_uri);
        setSecret(res.data.secret);
      })
      .catch(() => {
        setError("Sozlashni boshlab bo'lmadi. Qayta kirib ko'ring.");
      })
      .finally(() => setLoading(false));
  }, [bootstrapToken]);

  async function onVerify() {
    if (!bootstrapToken || code.length !== 6) return;
    setError("");
    setVerifying(true);
    try {
      const res = await authApi.verify2fa(bootstrapToken, code);
      const payload = res.data as TokenResponse;
      clearBootstrap(null);
      await setTokens(payload.access_token, payload.refresh_token);
      await setUser(payload.user);
      router.replace("/");
    } catch (err: unknown) {
      const status = (err as { response?: { status: number } })?.response?.status;
      if (status === 400) setError("Noto'g'ri kod. Qayta urinib ko'ring.");
      else if (status === 401) {
        setError("Sessiya muddati tugadi. Qayta kiring.");
        setTimeout(() => {
          clearBootstrap(null);
          router.replace("/login");
        }, 1500);
      } else setError("Tasdiqlash muvaffaqiyatsiz.");
    } finally {
      setVerifying(false);
    }
  }

  function cancel() {
    clearBootstrap(null);
    router.replace("/login");
  }

  if (loading) {
    return (
      <View className="flex-1 items-center justify-center bg-white">
        <ActivityIndicator size="large" />
        <Text className="text-slate-500 mt-3">Sozlanmoqda...</Text>
      </View>
    );
  }

  return (
    <ScrollView
      contentContainerStyle={{ flexGrow: 1, padding: 24 }}
      keyboardShouldPersistTaps="handled"
      className="bg-white"
    >
      <View className="items-center mb-6">
        <Text className="text-3xl mb-2">🔐</Text>
        <Text className="text-xl font-bold text-slate-900">2FA sozlash</Text>
        <Text className="text-sm text-slate-500 text-center mt-1">
          Rahbar akkauntingiz uchun ikki faktorli autentifikatsiya majburiy
        </Text>
      </View>

      {qrUri ? (
        <>
          <View className="gap-2 mb-4">
            <Text className="text-sm text-slate-700">
              1. Authenticator ilovasini oching (Google Authenticator, Authy).
            </Text>
            <Text className="text-sm text-slate-700">
              2. QR kodni skaner qiling yoki kalitni qo'lda kiriting.
            </Text>
            <Text className="text-sm text-slate-700">
              3. 6 xonali kodni kiriting.
            </Text>
          </View>

          <View className="items-center mb-4">
            <View className="bg-white p-3 rounded-lg border border-slate-200">
              <QRCode value={qrUri} size={180} />
            </View>
            {secret ? (
              <Text
                selectable
                className="text-xs font-mono text-slate-500 mt-3 text-center"
              >
                {secret}
              </Text>
            ) : null}
          </View>

          <Text className="text-sm text-slate-700 mb-1.5">Tasdiqlash kodi</Text>
          <TextInput
            className="border border-slate-300 rounded-lg px-3 h-12 text-base font-mono text-center tracking-widest text-slate-900 mb-3"
            placeholder="000000"
            placeholderTextColor="#94a3b8"
            keyboardType="number-pad"
            maxLength={6}
            value={code}
            onChangeText={(v) => setCode(v.replace(/\D/g, ""))}
            autoFocus
          />

          {error ? (
            <View className="bg-red-50 border border-red-200 rounded-md px-3 py-2 mb-3">
              <Text className="text-red-700 text-sm">{error}</Text>
            </View>
          ) : null}

          <View className="flex-row gap-3">
            <Pressable
              onPress={cancel}
              className="flex-1 h-12 rounded-lg items-center justify-center bg-slate-100 active:opacity-80"
            >
              <Text className="text-slate-900 font-semibold">Bekor</Text>
            </Pressable>
            <Pressable
              disabled={verifying || code.length !== 6}
              onPress={onVerify}
              className="flex-1 h-12 rounded-lg items-center justify-center bg-slate-900 active:opacity-80 disabled:opacity-40"
            >
              {verifying ? (
                <ActivityIndicator color="#ffffff" />
              ) : (
                <Text className="text-white font-semibold">Tasdiqlash</Text>
              )}
            </Pressable>
          </View>
        </>
      ) : (
        <View className="items-center">
          {error ? (
            <View className="bg-red-50 border border-red-200 rounded-md px-3 py-2 mb-4 w-full">
              <Text className="text-red-700 text-sm text-center">{error}</Text>
            </View>
          ) : null}
          <Pressable onPress={cancel}>
            <Text className="text-slate-900 underline">
              Kirish sahifasiga qaytish
            </Text>
          </Pressable>
        </View>
      )}
    </ScrollView>
  );
}
