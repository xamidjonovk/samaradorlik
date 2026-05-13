"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  loginSchema,
  type LoginInput,
} from "@hokimiyat/shared/validators/auth";
import { authApi } from "@hokimiyat/shared/api";
import { setTokens } from "@/lib/auth";
import { useAuthStore } from "@/store/authStore";
import type { TokenResponse, User } from "@hokimiyat/shared/types";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";

type FormData = LoginInput;

export default function LoginPage() {
  const router = useRouter();
  const setUser = useAuthStore((s) => s.setUser);
  const [need2fa, setNeed2fa] = useState(false);
  const [serverError, setServerError] = useState("");

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormData>({ resolver: zodResolver(loginSchema) });

  async function onSubmit(data: FormData) {
    setServerError("");
    try {
      const res = await authApi.login(
        data.username,
        data.password,
        data.totp_code,
      );
      const payload = res.data as
        | TokenResponse
        | {
            setup_2fa_required: true;
            bootstrap_token: string;
            expires_in: number;
            user: User;
          }
        | {
            must_change_password: true;
            password_change_token: string;
            expires_in: number;
            user: User;
          };

      if ("setup_2fa_required" in payload && payload.setup_2fa_required) {
        sessionStorage.setItem("bootstrap_token", payload.bootstrap_token);
        sessionStorage.setItem("bootstrap_user", JSON.stringify(payload.user));
        router.push("/setup-2fa");
        return;
      }

      if ("must_change_password" in payload && payload.must_change_password) {
        sessionStorage.setItem(
          "password_change_token",
          payload.password_change_token,
        );
        sessionStorage.setItem(
          "password_change_user",
          JSON.stringify(payload.user),
        );
        router.push("/change-password");
        return;
      }

      const tokens = payload as TokenResponse;
      setTokens(tokens.access_token, tokens.refresh_token, tokens.user);
      setUser(tokens.user);
      useAuthStore.getState().scheduleRefresh(tokens.expires_in);
      router.push("/dashboard");
    } catch (err: unknown) {
      const status = (
        err as { response?: { status: number; data?: { detail?: string } } }
      )?.response?.status;
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "";

      if (status === 401 && detail.includes("2FA")) {
        setNeed2fa(true);
        return;
      }
      if (status === 429) {
        setServerError("Juda ko'p urinish. Keyinroq qayta urinib ko'ring.");
        return;
      }
      setServerError("Foydalanuvchi nomi yoki parol noto'g'ri");
    }
  }

  return (
    <Card className="shadow-lg">
      <CardHeader className="text-center">
        <div className="mx-auto inline-flex items-center justify-center w-12 h-12 rounded-xl bg-primary/10 mb-2">
          <span className="text-2xl">🏛️</span>
        </div>
        <CardTitle className="text-2xl">Tizimga kirish</CardTitle>
        <CardDescription>Hokimiyat Samaradorlik Tizimi</CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="username">Foydalanuvchi nomi</Label>
            <Input
              id="username"
              type="text"
              autoComplete="username"
              placeholder="username"
              {...register("username")}
            />
            {errors.username && (
              <p className="text-destructive text-xs">
                {errors.username.message}
              </p>
            )}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="password">Parol</Label>
            <Input
              id="password"
              type="password"
              autoComplete="current-password"
              placeholder="••••••••"
              {...register("password")}
            />
            {errors.password && (
              <p className="text-destructive text-xs">
                {errors.password.message}
              </p>
            )}
          </div>

          {need2fa && (
            <div className="space-y-1.5">
              <Label htmlFor="totp">
                2FA Kodi <span className="text-primary">(majburiy)</span>
              </Label>
              <Input
                id="totp"
                type="text"
                inputMode="numeric"
                maxLength={6}
                placeholder="000000"
                autoFocus
                className="font-mono tracking-widest"
                {...register("totp_code")}
              />
              <p className="text-muted-foreground text-xs">
                Authenticator ilovangizdan 6 xonali kodni kiriting
              </p>
            </div>
          )}

          {serverError && (
            <div className="bg-destructive/10 border border-destructive/30 text-destructive text-sm px-3 py-2 rounded-md">
              {serverError}
            </div>
          )}

          <Button
            type="submit"
            disabled={isSubmitting}
            className="w-full min-h-11"
          >
            {isSubmitting
              ? "Tekshirilmoqda..."
              : need2fa
                ? "Tasdiqlash"
                : "Kirish"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
