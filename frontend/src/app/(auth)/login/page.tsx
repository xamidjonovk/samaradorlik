"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  loginSchema,
  type LoginInput,
} from "@hokimiyat/shared/validators/auth";
import { authApi } from "@hokimiyat/shared/api";
import { setTokens } from "@/lib/auth";
import { fetchMeNav } from "@/lib/permissionsApi";
import {
  currentHost,
  isMiniApp,
  miniAppLogin,
  type MiniAppFailure,
} from "@/lib/telegram";
import { useAuthStore } from "@/store/authStore";
import type { TokenResponse, User } from "@hokimiyat/shared/types";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";

/**
 * Where to send the user after login: their first permitted sidebar module.
 *
 * Falls back to /dashboard if the lookup fails — the layout's own route guard
 * will move them on if that page turns out to be denied, so a failed call here
 * never strands anyone.
 */
async function landingHref(): Promise<string> {
  try {
    const nav = await fetchMeNav();
    return nav.landing_href ?? "/dashboard";
  } catch {
    return "/dashboard";
  }
}

type FormData = LoginInput;

export default function LoginPage() {
  const router = useRouter();
  const setUser = useAuthStore((s) => s.setUser);
  const [need2fa, setNeed2fa] = useState(false);
  const [serverError, setServerError] = useState("");
  // Stays true from a successful auth through the route transition. react-hook-form's
  // isSubmitting drops the instant onSubmit returns, but the dashboard can take a
  // few seconds to render — without this the button would look idle ("stuck").
  const [redirecting, setRedirecting] = useState(false);

  // Inside Telegram, seeing this form at all is a failure mode: the Mini App
  // carries a signed identity, so the credentials step should be skipped.
  // Starts true only in the Mini App so the browser form is never hidden.
  const [tgAuthPending, setTgAuthPending] = useState(false);
  // Nima uchun avtomatik kirish bo'lmagani. Ilgari bu jimgina yutilardi va
  // ekranda shunchaki parol formasi turardi — sababini topish uchun server
  // loglarini titish kerak bo'lardi.
  const [tgFailure, setTgFailure] = useState<MiniAppFailure | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormData>({ resolver: zodResolver(loginSchema) });

  // Telegram Mini App auto-login. Also runs in TelegramProvider at the app
  // root; whichever wins the race, the other finds tokens already set. Kept
  // here as well because an auth-gated route redirects here the instant it
  // sees no refresh cookie, which can preempt the root-level attempt.
  useEffect(() => {
    if (!isMiniApp()) return;
    let cancelled = false;
    setTgAuthPending(true);

    void miniAppLogin()
      .then((result) => {
        if (cancelled) return;
        if (!result.ok) {
          // Sababi ekranda ko'rsatiladi — pastdagi forma baribir ishlaydi.
          setTgFailure(result.reason);
          setTgAuthPending(false);
          return;
        }
        const { tokens } = result;
        setTokens(tokens.access_token, tokens.refresh_token, tokens.user);
        setUser(tokens.user);
        useAuthStore.getState().scheduleRefresh(tokens.expires_in);
        setRedirecting(true);
        void landingHref().then((href) => router.replace(href));
      })
      .catch(() => {
        if (!cancelled) {
          setTgFailure("network");
          setTgAuthPending(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [router, setUser]);

  if (tgAuthPending) {
    return (
      <section
        role="status"
        aria-live="polite"
        className="bg-white border border-[#d8d8d8] shadow-sm px-8 py-12 flex flex-col items-center gap-3"
      >
        <div
          aria-hidden
          className="h-10 w-10 animate-spin rounded-full border-2 border-[#d8d8d8] border-t-[#154273]"
        />
        <p className="text-sm text-[#535353]">Telegram orqali kirilmoqda...</p>
      </section>
    );
  }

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
        setRedirecting(true);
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
        setRedirecting(true);
        router.push("/change-password");
        return;
      }

      const tokens = payload as TokenResponse;
      setTokens(tokens.access_token, tokens.refresh_token, tokens.user);
      setUser(tokens.user);
      useAuthStore.getState().scheduleRefresh(tokens.expires_in);
      setRedirecting(true);
      router.push(await landingHref());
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
    <section className="bg-white border border-[#d8d8d8] shadow-sm">
      <div className="flex">
        <div aria-hidden className="w-1.5 bg-[#154273]" />
        <div className="flex-1 px-6 sm:px-8 py-7">
          <div className="flex items-center gap-3 mb-6">
            <div className="leading-tight">
              <div className="text-[10px] uppercase tracking-[0.22em] text-[#535353]">
                Rasmiy kirish
              </div>
              <h1 className="text-xl font-semibold tracking-wide text-[#154273]">
                KOTIBYAT
              </h1>
            </div>
          </div>

          <div className="border-l-2 border-[#94c11f] pl-3 mb-6">
            <p className="text-sm text-[#0a0a0a]">
              Samaradorlik tizimiga xizmat ma&apos;lumotlari bilan kiring.
            </p>
          </div>

          {tgFailure && tgFailure !== "not_miniapp" && (
            <MiniAppNotice reason={tgFailure} />
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            <div className="space-y-1.5">
              <Label
                htmlFor="username"
                className="text-xs uppercase tracking-wider text-[#154273]"
              >
                Foydalanuvchi nomi
              </Label>
              <Input
                id="username"
                type="text"
                autoComplete="username"
                placeholder="username"
                className="rounded-none border-[#767676] focus-visible:ring-0 focus-visible:border-[#154273] focus-visible:shadow-[0_0_0_2px_#154273]"
                {...register("username")}
              />
              {errors.username && (
                <p className="text-destructive text-xs">
                  {errors.username.message}
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label
                htmlFor="password"
                className="text-xs uppercase tracking-wider text-[#154273]"
              >
                Parol
              </Label>
              <Input
                id="password"
                type="password"
                autoComplete="current-password"
                placeholder="••••••••"
                className="rounded-none border-[#767676] focus-visible:ring-0 focus-visible:border-[#154273] focus-visible:shadow-[0_0_0_2px_#154273]"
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
                <Label
                  htmlFor="totp"
                  className="text-xs uppercase tracking-wider text-[#154273]"
                >
                  2FA Kodi{" "}
                  <span className="text-[#a90061] normal-case">(majburiy)</span>
                </Label>
                <Input
                  id="totp"
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  placeholder="000000"
                  autoFocus
                  className="rounded-none border-[#767676] font-mono tracking-widest focus-visible:ring-0 focus-visible:border-[#154273] focus-visible:shadow-[0_0_0_2px_#154273]"
                  {...register("totp_code")}
                />
                <p className="text-[#535353] text-xs">
                  Authenticator ilovangizdan 6 xonali kodni kiriting
                </p>
              </div>
            )}

            {serverError && (
              <div className="border-l-4 border-[#a90061] bg-[#fbe8f0] text-[#a90061] text-sm px-3 py-2">
                {serverError}
              </div>
            )}

            <Button
              type="submit"
              loading={isSubmitting || redirecting}
              className="w-full min-h-11 rounded-none bg-[#154273] hover:bg-[#0d2e51] text-white font-semibold tracking-wide uppercase text-sm"
            >
              {isSubmitting
                ? "Tekshirilmoqda..."
                : redirecting
                  ? "Yo'naltirilmoqda..."
                  : need2fa
                    ? "Tasdiqlash"
                    : "Kirish"}
            </Button>
          </form>

          <p className="mt-6 pt-4 border-t border-[#e6e6e6] text-[11px] text-[#535353]">
            Ruxsatsiz kirish urinishlari qayd etiladi va tegishli choralar
            ko&apos;riladi.
          </p>
        </div>
      </div>
    </section>
  );
}

/**
 * Telegram ichida avtomatik kirish bo'lmaganda chiqadigan tushuntirish.
 *
 * NEGA MANZIL KO'RSATILADI: Telegram manzil satrini yashiradi, shuning uchun
 * mini app noto'g'ri nusxaga (masalan ishlab turgan saytga) yo'naltirilgan
 * bo'lsa, buni ekrandan bilib bo'lmasdi. Manzil ko'rinib tursa, sozlama
 * xatosi bir qarashda ayon bo'ladi.
 */
function MiniAppNotice({ reason }: { reason: MiniAppFailure }) {
  const TEXT: Record<Exclude<MiniAppFailure, "not_miniapp">, string> = {
    unauthorized:
      "Telegram hisobingiz bu tizimga bog'lanmagan yoki ilova boshqa botga sozlangan. Pastdan kiring, so'ng profilda Telegramni ulang.",
    forbidden:
      "Bu hisob Telegram orqali kira olmaydi: parolni almashtirish yoki ikki bosqichli tasdiq talab qilinadi.",
    network: "Serverga ulanib bo'lmadi. Aloqani tekshirib, qaytadan urinib ko'ring.",
    server: "Serverda xatolik. Birozdan keyin qaytadan urinib ko'ring.",
  };

  return (
    <div
      role="status"
      className="mb-6 border-l-2 border-[#d97706] bg-[#fffbeb] px-3 py-2.5"
    >
      <p className="text-[12.5px] text-[#7c2d12]">
        {TEXT[reason as Exclude<MiniAppFailure, "not_miniapp">]}
      </p>
      <p className="mt-1 text-[11px] text-[#535353]">
        Manzil: <span className="font-mono">{currentHost()}</span>
      </p>
    </div>
  );
}
