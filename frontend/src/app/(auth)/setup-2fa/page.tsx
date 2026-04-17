"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { QRCodeSVG } from "qrcode.react";
import { authApi } from "@/lib/api";
import { setTokens } from "@/lib/auth";
import { useAuthStore } from "@/store/authStore";
import type { TokenResponse, User } from "@/types";

export default function Setup2FAPage() {
  const router = useRouter();
  const setUser = useAuthStore((s) => s.setUser);

  const [bootstrapToken, setBootstrapToken] = useState<string | null>(null);
  const [qrUri, setQrUri] = useState<string | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [error, setError] = useState("");

  // Bootstrap once on mount: load token from sessionStorage, call /2fa/setup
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
      router.push("/dashboard");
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
      <div className="bg-white rounded-2xl shadow-lg p-8 text-center">
        <div className="inline-block h-8 w-8 animate-spin rounded-full border-2 border-orange-500 border-t-transparent" />
        <p className="text-slate-500 text-sm mt-3">Sozlanmoqda...</p>
      </div>
    );
  }

  return (
    <div className="bg-white rounded-2xl shadow-lg p-8">
      <div className="mb-6 text-center">
        <div className="inline-flex items-center justify-center w-12 h-12 rounded-xl bg-orange-100 mb-4">
          <span className="text-2xl">🔐</span>
        </div>
        <h1 className="text-2xl font-bold text-slate-800">2FA sozlash</h1>
        <p className="text-slate-500 text-sm mt-1">
          Rahbar akkauntingiz uchun ikki faktorli autentifikatsiya majburiy
        </p>
      </div>

      {qrUri && (
        <>
          <ol className="text-sm text-slate-600 space-y-2 mb-5 list-decimal list-inside">
            <li>Authenticator ilovasini oching (Google Authenticator, Authy, 1Password).</li>
            <li>Quyidagi QR kodni skaner qiling yoki kalitni qo'lda kiriting.</li>
            <li>Ilovadagi 6 xonali kodni kiriting.</li>
          </ol>

          <div className="flex flex-col items-center mb-5">
            <div className="bg-white p-3 rounded-lg border border-slate-200">
              <QRCodeSVG value={qrUri} size={180} level="M" />
            </div>
            {secret && (
              <p className="text-xs font-mono text-slate-400 mt-3 select-all break-all max-w-xs text-center">
                {secret}
              </p>
            )}
          </div>

          <form onSubmit={onVerify} className="space-y-3">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Tasdiqlash kodi
              </label>
              <input
                type="text"
                inputMode="numeric"
                maxLength={6}
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                autoFocus
                className="w-full px-3 py-2 border border-orange-300 rounded-lg text-base font-mono tracking-[0.4em] text-center focus:outline-none focus:ring-2 focus:ring-orange-400"
                placeholder="000000"
              />
            </div>

            {error && (
              <div className="bg-red-50 border border-red-200 text-red-600 text-sm px-3 py-2 rounded-lg">
                {error}
              </div>
            )}

            <div className="flex gap-2 pt-1">
              <button
                type="button"
                onClick={cancel}
                className="flex-1 py-2.5 bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium rounded-lg text-sm"
              >
                Bekor
              </button>
              <button
                type="submit"
                disabled={verifying || code.length !== 6}
                className="flex-1 py-2.5 bg-orange-500 hover:bg-orange-600 disabled:opacity-50 text-white font-semibold rounded-lg text-sm"
              >
                {verifying ? "Tekshirilmoqda..." : "Tasdiqlash"}
              </button>
            </div>
          </form>
        </>
      )}

      {!qrUri && error && (
        <div className="text-center">
          <div className="bg-red-50 border border-red-200 text-red-600 text-sm px-3 py-2 rounded-lg mb-4">
            {error}
          </div>
          <button
            onClick={cancel}
            className="text-orange-500 hover:underline text-sm"
          >
            Kirish sahifasiga qaytish
          </button>
        </div>
      )}
    </div>
  );
}
