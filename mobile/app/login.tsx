import { useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  Text,
  TextInput,
  View,
} from "react-native";
import { useForm, Controller } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { router } from "expo-router";
import { loginSchema, type LoginInput } from "@hokimiyat/shared/validators/auth";
import type { TokenResponse, User } from "@hokimiyat/shared/types";
import { authApi } from "../src/lib/api";
import { setTokens } from "../src/lib/storage";
import { useAuthStore } from "../src/store/authStore";
import { useBootstrapStore } from "../src/store/bootstrapStore";
import { t } from "../src/i18n";

type Bootstrap2FA = {
  setup_2fa_required: true;
  bootstrap_token: string;
  expires_in: number;
  user: User;
};

export default function LoginScreen() {
  const setUser = useAuthStore((s) => s.setUser);
  const setBootstrap = useBootstrapStore((s) => s.setToken);

  const [need2fa, setNeed2fa] = useState(false);
  const [serverError, setServerError] = useState("");

  const {
    control,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginInput>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "", totp_code: "" },
  });

  async function onSubmit(data: LoginInput) {
    setServerError("");
    try {
      const res = await authApi.login(data.email, data.password, data.totp_code);
      const payload = res.data as TokenResponse | Bootstrap2FA;

      if ("setup_2fa_required" in payload && payload.setup_2fa_required) {
        setBootstrap(payload.bootstrap_token);
        router.replace("/setup-2fa");
        return;
      }

      const tokens = payload as TokenResponse;
      await setTokens(tokens.access_token, tokens.refresh_token);
      await setUser(tokens.user);
      router.replace("/");
    } catch (err: unknown) {
      const status = (err as { response?: { status: number; data?: { detail?: string } } })
        ?.response?.status;
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? "";

      if (status === 401 && detail.includes("2FA")) {
        setNeed2fa(true);
        return;
      }
      if (status === 429) {
        setServerError(t("auth.login.rateLimited"));
        return;
      }
      setServerError(t("auth.login.invalidCredentials"));
    }
  }

  return (
    <KeyboardAvoidingView
      behavior={Platform.OS === "ios" ? "padding" : undefined}
      className="flex-1 bg-white"
    >
      <ScrollView
        contentContainerStyle={{ flexGrow: 1, justifyContent: "center" }}
        keyboardShouldPersistTaps="handled"
      >
        <View className="px-6">
          <View className="items-center mb-8">
            <View className="w-14 h-14 rounded-xl bg-slate-100 items-center justify-center mb-3">
              <Text className="text-3xl">🏛️</Text>
            </View>
            <Text className="text-2xl font-bold text-slate-900">
              {t("auth.login.title")}
            </Text>
            <Text className="text-sm text-slate-500 mt-1">
              {t("auth.login.subtitle")}
            </Text>
          </View>

          <View className="gap-4">
            <Field label={t("auth.login.email")} error={errors.email?.message}>
              <Controller
                control={control}
                name="email"
                render={({ field: { onChange, onBlur, value } }) => (
                  <TextInput
                    className="border border-slate-300 rounded-lg px-3 h-12 text-base text-slate-900"
                    placeholder={t("auth.login.emailPlaceholder")}
                    placeholderTextColor="#94a3b8"
                    keyboardType="email-address"
                    autoCapitalize="none"
                    autoComplete="email"
                    value={value}
                    onChangeText={onChange}
                    onBlur={onBlur}
                  />
                )}
              />
            </Field>

            <Field label={t("auth.login.password")} error={errors.password?.message}>
              <Controller
                control={control}
                name="password"
                render={({ field: { onChange, onBlur, value } }) => (
                  <TextInput
                    className="border border-slate-300 rounded-lg px-3 h-12 text-base text-slate-900"
                    placeholder="••••••••"
                    placeholderTextColor="#94a3b8"
                    secureTextEntry
                    autoComplete="password"
                    value={value}
                    onChangeText={onChange}
                    onBlur={onBlur}
                  />
                )}
              />
            </Field>

            {need2fa && (
              <Field label={t("auth.login.totp")}>
                <Controller
                  control={control}
                  name="totp_code"
                  render={({ field: { onChange, onBlur, value } }) => (
                    <TextInput
                      className="border border-slate-300 rounded-lg px-3 h-12 text-base font-mono tracking-widest text-center text-slate-900"
                      placeholder="000000"
                      placeholderTextColor="#94a3b8"
                      keyboardType="number-pad"
                      maxLength={6}
                      autoFocus
                      value={value ?? ""}
                      onChangeText={onChange}
                      onBlur={onBlur}
                    />
                  )}
                />
                <Text className="text-xs text-slate-500 mt-1">
                  {t("auth.login.totpHelp")}
                </Text>
              </Field>
            )}

            {serverError ? (
              <View className="bg-red-50 border border-red-200 rounded-md px-3 py-2">
                <Text className="text-red-700 text-sm">{serverError}</Text>
              </View>
            ) : null}

            <Pressable
              disabled={isSubmitting}
              onPress={handleSubmit(onSubmit)}
              className="bg-slate-900 h-12 rounded-lg items-center justify-center mt-2 active:opacity-80"
            >
              {isSubmitting ? (
                <ActivityIndicator color="#ffffff" />
              ) : (
                <Text className="text-white font-semibold text-base">
                  {need2fa ? t("common.confirm") : t("auth.login.submit")}
                </Text>
              )}
            </Pressable>
          </View>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

function Field({
  label,
  error,
  children,
}: {
  label: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <View>
      <Text className="text-sm text-slate-700 mb-1.5">{label}</Text>
      {children}
      {error ? <Text className="text-red-600 text-xs mt-1">{error}</Text> : null}
    </View>
  );
}
