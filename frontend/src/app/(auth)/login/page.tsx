"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { authApi } from "@/lib/api";
import { setTokens } from "@/lib/auth";
import { useAuthStore } from "@/store/authStore";
import type { TokenResponse, User } from "@/types";

const schema = z.object({
  email: z.string().email("Noto'g'ri email"),
  password: z.string().min(1, "Parol kiritilmadi"),
  totp_code: z.string().optional(),
});
type FormData = z.infer<typeof schema>;

export default function LoginPage() {
  const router = useRouter();
  const setUser = useAuthStore((s) => s.setUser);
  const [need2fa, setNeed2fa] = useState(false);
  const [serverError, setServerError] = useState("");

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormData>({ resolver: zodResolver(schema) });

  async function onSubmit(data: FormData) {
    setServerError("");
    try {
      const res = await authApi.login(data.email, data.password, data.totp_code);
      const payload = res.data as TokenResponse | { setup_2fa_required: true; bootstrap_token: string; expires_in: number; user: User };

      // First-login bootstrap path (rahbar / super_admin without 2FA yet)
      if ("setup_2fa_required" in payload && payload.setup_2fa_required) {
        sessionStorage.setItem("bootstrap_token", payload.bootstrap_token);
        sessionStorage.setItem("bootstrap_user", JSON.stringify(payload.user));
        router.push("/setup-2fa");
        return;
      }

      const tokens = payload as TokenResponse;
      setTokens(tokens.access_token, tokens.refresh_token, tokens.user);
      setUser(tokens.user);
      router.push("/dashboard");
    } catch (err: unknown) {
      const status = (err as { response?: { status: number; data?: { detail?: string } } })?.response?.status;
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? "";

      // Existing-user 2FA challenge: backend returns 401 "Invalid 2FA code" on missing/wrong code
      if (status === 401 && detail.includes("2FA")) {
        setNeed2fa(true);
        return;
      }
      if (status === 429) {
        setServerError("Juda ko'p urinish. Keyinroq qayta urinib ko'ring.");
        return;
      }
      setServerError("Email yoki parol noto'g'ri");
    }
  }

  return (
    <div className="bg-white rounded-2xl shadow-lg p-8">
      {/* Header */}
      <div className="mb-8 text-center">
        <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl bg-orange-100 mb-4">
          <span className="text-2xl">🏛️</span>
        </div>
        <h1 className="text-2xl font-bold text-slate-800">Tizimga kirish</h1>
        <p className="text-slate-500 text-sm mt-1">Hokimiyat Samaradorlik Tizimi</p>
      </div>

      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        {/* Email */}
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">Email</label>
          <input
            type="email"
            autoComplete="email"
            {...register("email")}
            className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-orange-400 focus:border-transparent"
            placeholder="ism@hokimiyat.uz"
          />
          {errors.email && <p className="text-red-500 text-xs mt-1">{errors.email.message}</p>}
        </div>

        {/* Password */}
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">Parol</label>
          <input
            type="password"
            autoComplete="current-password"
            {...register("password")}
            className="w-full px-3 py-2 border border-slate-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-orange-400 focus:border-transparent"
            placeholder="••••••••"
          />
          {errors.password && <p className="text-red-500 text-xs mt-1">{errors.password.message}</p>}
        </div>

        {/* 2FA — shown after first submit if server requires it */}
        {need2fa && (
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              2FA Kodi <span className="text-orange-500">(majburiy)</span>
            </label>
            <input
              type="text"
              inputMode="numeric"
              maxLength={6}
              {...register("totp_code")}
              className="w-full px-3 py-2 border border-orange-300 rounded-lg text-sm font-mono tracking-widest focus:outline-none focus:ring-2 focus:ring-orange-400"
              placeholder="000000"
              autoFocus
            />
            <p className="text-slate-400 text-xs mt-1">Authenticator ilovangizdan 6 xonali kodni kiriting</p>
          </div>
        )}

        {/* Server error */}
        {serverError && (
          <div className="bg-red-50 border border-red-200 text-red-600 text-sm px-3 py-2 rounded-lg">
            {serverError}
          </div>
        )}

        <button
          type="submit"
          disabled={isSubmitting}
          className="w-full py-2.5 bg-orange-500 hover:bg-orange-600 disabled:opacity-50 text-white font-semibold rounded-lg transition-colors text-sm"
        >
          {isSubmitting ? "Tekshirilmoqda..." : need2fa ? "Tasdiqlash" : "Kirish"}
        </button>
      </form>
    </div>
  );
}
