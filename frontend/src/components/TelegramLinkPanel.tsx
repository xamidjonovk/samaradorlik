"use client";

/**
 * TelegramLinkPanel — the Telegram account linking handshake UI
 * (samaradorlik-47k.4 / TG-4).
 *
 * Shared by the first-login gate (/link-telegram) and the profile settings
 * entry, so both paths behave identically:
 *
 *   phone input (+998 ## ### ## ##) → POST link/init → deeplink button + QR
 *   → poll link/status until `linked` (or the token expires).
 *
 * Polling stops on link, on expiry, and on unmount — a stray interval would
 * keep hitting the API from a backgrounded tab.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { telegramApi } from "@hokimiyat/shared/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

const POLL_INTERVAL_MS = 3000;

export type TelegramLinkStatus = "pending" | "linked" | "expired" | "rejected";

interface StatusResponse {
  status: TelegramLinkStatus | null;
  linked: boolean;
  phone: string | null;
  expires_at: string | null;
}

interface InitResponse {
  deeplink: string;
  token: string;
  expires_at: string;
}

/** Format raw digits as `+998 90 123 45 67` while the user types. */
export function formatUzPhone(raw: string): string {
  let digits = raw.replace(/\D/g, "");
  // Treat a leading 998 as the country code, not as subscriber digits.
  if (digits.startsWith("998")) digits = digits.slice(3);
  digits = digits.slice(0, 9);

  const parts = [
    digits.slice(0, 2),
    digits.slice(2, 5),
    digits.slice(5, 7),
    digits.slice(7, 9),
  ].filter(Boolean);

  return parts.length ? `+998 ${parts.join(" ")}` : "+998 ";
}

/** Digits-only payload the API expects: `+998#########`. */
export function toE164(masked: string): string {
  let digits = masked.replace(/\D/g, "");
  if (digits.startsWith("998")) digits = digits.slice(3);
  return `+998${digits.slice(0, 9)}`;
}

export function isCompleteUzPhone(masked: string): boolean {
  let digits = masked.replace(/\D/g, "");
  if (digits.startsWith("998")) digits = digits.slice(3);
  return digits.length === 9;
}

interface Props {
  /** Rendered after a successful link — e.g. a "Continue" button on first login. */
  onLinked?: () => void;
  /** Copy shown above the form. */
  description?: string;
}

export default function TelegramLinkPanel({ onLinked, description }: Props) {
  const [phone, setPhone] = useState("+998 ");
  const [deeplink, setDeeplink] = useState<string | null>(null);
  const [status, setStatus] = useState<TelegramLinkStatus | null>(null);
  const [linked, setLinked] = useState(false);
  const [linkedPhone, setLinkedPhone] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  // Shu sessiyada havola olinganmi. Muddat tugagani haqidagi ogohlantirish
  // FAQAT shu bayroq bilan ko'rsatiladi: aks holda oldingi kirishdan qolgan
  // eski `expired` qator sabab, foydalanuvchi sahifani birinchi ochganda ham
  // «Havola muddati tugagan» yozuvi turardi — hech qanday havola olmagan
  // bo'lsa ham. Eng ko'p shikoyat qilingan chalkashlik shu edi.
  const [issued, setIssued] = useState(false);

  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  // onLinked is invoked from inside the poll callback; keep the latest
  // reference without making the callback itself a dependency.
  const onLinkedRef = useRef(onLinked);
  onLinkedRef.current = onLinked;

  const stopPolling = useCallback(() => {
    if (timerRef.current !== null) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const applyStatus = useCallback(
    (data: StatusResponse) => {
      setStatus(data.status);
      if (data.linked) {
        setLinked(true);
        setLinkedPhone(data.phone);
        stopPolling();
        onLinkedRef.current?.();
        return;
      }
      if (data.status === "expired") {
        // Token is dead — drop the deeplink so the user reissues.
        setDeeplink(null);
        stopPolling();
      }
    },
    [stopPolling],
  );

  // Initial state: a returning user may already be linked.
  useEffect(() => {
    let cancelled = false;
    telegramApi
      .status()
      .then((res) => {
        if (!cancelled) applyStatus(res.data as StatusResponse);
      })
      .catch(() => {
        /* first load failure is non-fatal — the form still works */
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [applyStatus]);

  useEffect(() => stopPolling, [stopPolling]);

  const startPolling = useCallback(() => {
    stopPolling();
    timerRef.current = setInterval(async () => {
      try {
        const res = await telegramApi.status();
        applyStatus(res.data as StatusResponse);
      } catch {
        /* transient poll failure — keep polling */
      }
    }, POLL_INTERVAL_MS);
  }, [applyStatus, stopPolling]);

  /** Yangi havola olish — birinchi yuborishda ham, muddat tugagach ham shu. */
  const issueLink = useCallback(async () => {
    if (!isCompleteUzPhone(phone) || submitting) return;

    setError("");
    setSubmitting(true);
    try {
      const res = await telegramApi.init(toE164(phone));
      const data = res.data as InitResponse;
      setDeeplink(data.deeplink);
      setStatus("pending");
      setIssued(true);
      startPolling();
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      setError(
        status === 503
          ? "Telegram bot sozlanmagan. Administratorga murojaat qiling."
          : "Havolani olishda xatolik. Qayta urinib ko'ring.",
      );
    } finally {
      setSubmitting(false);
    }
  }, [phone, startPolling, submitting]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    await issueLink();
  }

  function reset() {
    setDeeplink(null);
    setStatus(null);
    setError("");
    setIssued(false);
    stopPolling();
  }

  if (loading) {
    return <p className="text-sm text-muted-foreground">Yuklanmoqda...</p>;
  }

  if (linked) {
    return (
      <div className="space-y-3" data-testid="tg-linked">
        <div className="flex items-center gap-2 text-green-600">
          <span aria-hidden>✅</span>
          <span className="font-medium">Telegram hisobingiz bog&apos;langan</span>
        </div>
        {linkedPhone && (
          <p className="text-sm text-muted-foreground">Raqam: {linkedPhone}</p>
        )}
        <Button
          variant="outline"
          onClick={() => {
            setLinked(false);
            reset();
          }}
        >
          Qayta bog&apos;lash
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {description && (
        <p className="text-sm text-muted-foreground">{description}</p>
      )}

      {!deeplink ? (
        <form onSubmit={onSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="tg-phone">Telefon raqamingiz</Label>
            <Input
              id="tg-phone"
              inputMode="tel"
              autoComplete="tel"
              value={phone}
              placeholder="+998 90 123 45 67"
              onChange={(e) => setPhone(formatUzPhone(e.target.value))}
            />
            <p className="text-xs text-muted-foreground">
              Telegramda ulashadigan raqamingiz bilan bir xil bo&apos;lishi kerak.
            </p>
          </div>

          {error && <p className="text-sm text-red-600">{error}</p>}

          <Button
            type="submit"
            disabled={!isCompleteUzPhone(phone) || submitting}
          >
            {submitting ? "Yuborilmoqda..." : "Davom etish"}
          </Button>
        </form>
      ) : (
        <div className="space-y-4" data-testid="tg-deeplink">
          <p className="text-sm">
            Telegramni oching va <b>&laquo;📱 Raqamni ulashish&raquo;</b> tugmasini
            bosing.
          </p>

          <div className="flex flex-col items-start gap-4 sm:flex-row sm:items-center">
            <a href={deeplink} target="_blank" rel="noopener noreferrer">
              <Button type="button">Telegramda ochish</Button>
            </a>
            <div className="rounded-md bg-white p-2">
              <QRCodeSVG value={deeplink} size={132} />
            </div>
          </div>

          {status === "pending" && (
            <p className="text-sm text-muted-foreground">
              Tasdiqlash kutilmoqda...
            </p>
          )}

          <Button type="button" variant="outline" onClick={reset}>
            Raqamni o&apos;zgartirish
          </Button>
        </div>
      )}

      {/* `issued` — qarang: state e'lonidagi izoh. Faqat shu sessiyada havola
          olingan bo'lsa ogohlantiramiz. */}
      {issued && status === "expired" && (
        <div className="space-y-2 rounded-md border border-amber-300 bg-amber-50 p-3 dark:border-amber-500/40 dark:bg-amber-500/10">
          <p className="text-sm text-amber-700 dark:text-amber-400">
            Havola muddati tugadi. Yangi havola oling — raqamni qayta kiritish
            shart emas.
          </p>
          <Button type="button" size="sm" onClick={() => void issueLink()} disabled={submitting}>
            {submitting ? "Olinmoqda..." : "Yangi havola olish"}
          </Button>
        </div>
      )}
    </div>
  );
}
