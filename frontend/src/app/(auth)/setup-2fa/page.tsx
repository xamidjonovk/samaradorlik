"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { QRCodeSVG } from "qrcode.react";
import { authApi } from "@hokimiyat/shared/api";
import { setTokens } from "@/lib/auth";
import { useAuthStore } from "@/store/authStore";
import type { TokenResponse } from "@hokimiyat/shared/types";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";

export default function Setup2FAPage() {
  const router = useRouter();
  const setUser = useAuthStore((s) => s.setUser);

  const [bootstrapToken, setBootstrapToken] = useState<string | null>(null);
  const [qrUri, setQrUri] = useState<string | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [redirecting, setRedirecting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const token = sessionStorage.getItem("bootstrap_token");
    if (!token) {
      router.replace("/login");
      return;
    }
    setBootstrapToken(token);

    authApi
      .setup2fa(token)
      .then((res) => {
        setQrUri(res.data.qr_uri);
        setSecret(res.data.secret);
      })
      .catch(() => {
        setError("Sozlashni boshlab bo'lmadi. Qayta kirib ko'ring.");
      })
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function onVerify(e: React.FormEvent) {
    e.preventDefault();
    if (!bootstrapToken || code.length !== 6) return;

    setError("");
    setVerifying(true);
    try {
      const res = await authApi.verify2fa(bootstrapToken, code);
      const payload = res.data as TokenResponse;

      sessionStorage.removeItem("bootstrap_token");
      sessionStorage.removeItem("bootstrap_user");

      setTokens(payload.access_token, payload.refresh_token, payload.user);
      setUser(payload.user);
      useAuthStore.getState().scheduleRefresh(payload.expires_in);
      setRedirecting(true);
      router.push("/dashboard");
      return;
    } catch (err: unknown) {
      const status = (err as { response?: { status: number } })?.response?.status;
      if (status === 400) {
        setError("Noto'g'ri kod. Qayta urinib ko'ring.");
      } else if (status === 401) {
        setError("Sessiya muddati tugadi. Qayta kiring.");
        setTimeout(() => router.replace("/login"), 1500);
      } else {
        setError("Tasdiqlash muvaffaqiyatsiz.");
      }
    } finally {
      setVerifying(false);
    }
  }

  function cancel() {
    sessionStorage.removeItem("bootstrap_token");
    sessionStorage.removeItem("bootstrap_user");
    router.replace("/login");
  }

  if (loading) {
    return (
      <Card className="shadow-lg">
        <CardContent className="p-8 text-center">
          <div className="inline-block h-8 w-8 animate-spin rounded-full border-2 border-primary border-t-transparent" />
          <p className="text-muted-foreground text-sm mt-3">Sozlanmoqda...</p>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="shadow-lg">
      <CardHeader className="text-center">
        <div className="mx-auto inline-flex items-center justify-center w-12 h-12 rounded-xl bg-primary/10 mb-2">
          <span className="text-2xl">🔐</span>
        </div>
        <CardTitle className="text-2xl">2FA sozlash</CardTitle>
        <CardDescription>
          Rahbar akkauntingiz uchun ikki faktorli autentifikatsiya majburiy
        </CardDescription>
      </CardHeader>
      <CardContent>
        {qrUri && (
          <>
            <ol className="text-sm text-muted-foreground space-y-2 mb-5 list-decimal list-inside">
              <li>Authenticator ilovasini oching (Google Authenticator, Authy, 1Password).</li>
              <li>Quyidagi QR kodni skaner qiling yoki kalitni qo'lda kiriting.</li>
              <li>Ilovadagi 6 xonali kodni kiriting.</li>
            </ol>

            <div className="flex flex-col items-center mb-5">
              <div className="bg-white p-3 rounded-lg border">
                <QRCodeSVG value={qrUri} size={180} level="M" />
              </div>
              {secret && (
                <p className="text-xs font-mono text-muted-foreground mt-3 select-all break-all max-w-xs text-center">
                  {secret}
                </p>
              )}
            </div>

            <form onSubmit={onVerify} className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="code">Tasdiqlash kodi</Label>
                <Input
                  id="code"
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  value={code}
                  onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                  autoFocus
                  className="font-mono tracking-[0.4em] text-center text-base"
                  placeholder="000000"
                />
              </div>

              {error && (
                <div className="bg-destructive/10 border border-destructive/30 text-destructive text-sm px-3 py-2 rounded-md">
                  {error}
                </div>
              )}

              <div className="flex gap-2 pt-1">
                <Button type="button" variant="secondary" onClick={cancel} disabled={verifying || redirecting} className="flex-1">
                  Bekor
                </Button>
                <Button type="submit" loading={verifying || redirecting} disabled={code.length !== 6} className="flex-1">
                  {redirecting
                    ? "Yo'naltirilmoqda..."
                    : verifying
                      ? "Tekshirilmoqda..."
                      : "Tasdiqlash"}
                </Button>
              </div>
            </form>
          </>
        )}

        {!qrUri && error && (
          <div className="text-center">
            <div className="bg-destructive/10 border border-destructive/30 text-destructive text-sm px-3 py-2 rounded-md mb-4">
              {error}
            </div>
            <Button variant="link" onClick={cancel}>
              Kirish sahifasiga qaytish
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
