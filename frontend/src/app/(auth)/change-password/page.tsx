"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { authApi } from "@hokimiyat/shared/api";
import type { TokenResponse, User } from "@hokimiyat/shared/types";
import { setTokens } from "@/lib/auth";
import { useAuthStore } from "@/store/authStore";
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

export default function ChangePasswordPage() {
  const router = useRouter();
  const setUser = useAuthStore((s) => s.setUser);

  const [token, setToken] = useState<string | null>(null);
  const [pendingUser, setPendingUser] = useState<User | null>(null);
  const [pw, setPw] = useState("");
  const [confirm, setConfirm] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [redirecting, setRedirecting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const t = sessionStorage.getItem("password_change_token");
    if (!t) {
      router.replace("/login");
      return;
    }
    setToken(t);
    const raw = sessionStorage.getItem("password_change_user");
    if (raw) {
      try {
        setPendingUser(JSON.parse(raw) as User);
      } catch {
        // stored value corrupt — fall back to anonymous flow
      }
    }
  }, [router]);

  function cancel() {
    sessionStorage.removeItem("password_change_token");
    sessionStorage.removeItem("password_change_user");
    router.replace("/login");
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setError("");

    if (pw.length < 8) {
      setError("Yangi parol kamida 8 belgi bo'lishi kerak.");
      return;
    }
    if (pw !== confirm) {
      setError("Parollar mos kelmadi.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await authApi.changePassword(token, pw);
      const payload = res.data as TokenResponse;

      sessionStorage.removeItem("password_change_token");
      sessionStorage.removeItem("password_change_user");

      setTokens(payload.access_token, payload.refresh_token, payload.user);
      setUser(payload.user);
      useAuthStore.getState().scheduleRefresh(payload.expires_in);
      setRedirecting(true);
      router.push("/dashboard");
      return;
    } catch (err: unknown) {
      const status = (err as { response?: { status: number } })?.response?.status;
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        "";
      if (status === 400 && detail.toLowerCase().includes("differ")) {
        setError("Yangi parol vaqtinchalik paroldan farq qilishi kerak.");
      } else if (status === 400) {
        setError("Parol talablarga javob bermaydi (8–128 belgi).");
      } else if (status === 401) {
        setError("Vaqtinchalik token muddati tugadi. Qayta kiring.");
        setTimeout(cancel, 1500);
      } else {
        setError("Parolni yangilab bo'lmadi. Qayta urinib ko'ring.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card className="shadow-lg">
      <CardHeader className="text-center">
        <div className="mx-auto inline-flex items-center justify-center w-12 h-12 rounded-xl bg-primary/10 mb-2">
          <span className="text-2xl">🔑</span>
        </div>
        <CardTitle className="text-2xl">Yangi parol o&apos;rnatish</CardTitle>
        <CardDescription>
          {pendingUser
            ? `${pendingUser.full_name}, administrator parolingizni vaqtincha o'zgartirdi.`
            : "Administrator parolingizni vaqtincha o'zgartirdi."}{" "}
          Davom etish uchun yangi parol kiriting.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={onSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="new-pw">Yangi parol (kamida 8 belgi)</Label>
            <Input
              id="new-pw"
              type="password"
              autoComplete="new-password"
              value={pw}
              onChange={(e) => setPw(e.target.value)}
              autoFocus
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="confirm-pw">Parolni tasdiqlang</Label>
            <Input
              id="confirm-pw"
              type="password"
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
            />
          </div>

          {error && (
            <div className="bg-destructive/10 border border-destructive/30 text-destructive text-sm px-3 py-2 rounded-md">
              {error}
            </div>
          )}

          <div className="flex gap-2">
            <Button
              type="button"
              variant="secondary"
              onClick={cancel}
              className="flex-1"
              disabled={submitting || redirecting}
            >
              Bekor
            </Button>
            <Button
              type="submit"
              loading={submitting || redirecting}
              disabled={pw.length < 8 || pw !== confirm}
              className="flex-1"
            >
              {redirecting
                ? "Yo'naltirilmoqda…"
                : submitting
                  ? "Saqlanmoqda…"
                  : "Saqlash"}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
