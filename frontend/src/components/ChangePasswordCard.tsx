"use client";

/**
 * Parolni o'zgartirish formasi. Ikki rejimda ishlatiladi:
 *
 *   mode="initial" (standart) — /link-telegram sahifasida. Faqat xodim hali
 *     dastlabki parol bilan yurgan bo'lsa (`user.password_changed_at` bo'sh)
 *     ko'rinadi, sariq ogohlantirish ko'rinishida. Hisoblar hammaga BIR XIL
 *     dastlabki parol bilan yaratiladi (`users/api.create_user`), bu esa admin
 *     qilgan «reset» emas — shuning uchun `must_change_password` gate'i bu
 *     holatda ishlamaydi va xodim o'sha umumiy parol bilan yuraverardi.
 *
 *   mode="always" — profil sahifasida. Har doim ko'rinadi, oddiy ko'rinishda:
 *     parolni istalgan paytda almashtirish xodimning o'z ixtiyorida.
 *
 * Ikkalasi ham bitta endpointga boradi: `POST /auth/me/password`.
 */

import { useState } from "react";
import { authApi } from "@hokimiyat/shared/api";
import { useAuthStore } from "@/store/authStore";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";

const MIN_LENGTH = 8;

export default function ChangePasswordCard({
  mode = "initial",
}: {
  mode?: "initial" | "always";
}) {
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);

  const [current, setCurrent] = useState("");
  const [pw, setPw] = useState("");
  const [confirm, setConfirm] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  // Backend NULL qaytarsa — hali o'zgartirilmagan. Foydalanuvchi hali
  // yuklanmagan bo'lsa forma ko'rsatilmaydi (keyingi renderda chiqadi).
  const needsChange = !!user && !user.password_changed_at;
  const gated = mode === "initial";

  if (gated && !needsChange && !done) return null;

  if (done && gated) {
    return (
      <div
        className="rounded-md border border-green-300 bg-green-50 p-3 text-sm text-green-700 dark:border-green-500/40 dark:bg-green-500/10 dark:text-green-400"
        data-testid="pw-changed"
      >
        ✅ Parolingiz o&apos;zgartirildi. Keyingi safar yangi parol bilan kiring.
      </div>
    );
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");

    if (pw.length < MIN_LENGTH) {
      setError(`Yangi parol kamida ${MIN_LENGTH} belgi bo'lishi kerak.`);
      return;
    }
    if (pw !== confirm) {
      setError("Parollar mos kelmadi.");
      return;
    }
    if (pw === current) {
      setError("Yangi parol joriy paroldan farq qilishi kerak.");
      return;
    }

    setSubmitting(true);
    try {
      await authApi.changeOwnPassword(current, pw);
      // Store'dagi foydalanuvchini ham yangilaymiz, aks holda sahifa qayta
      // yuklanmaguncha forma turaverardi.
      if (user) setUser({ ...user, password_changed_at: new Date().toISOString() });
      setDone(true);
      if (!gated) {
        // Profil rejimida forma joyida qoladi — maydonlarni tozalaymiz, aks
        // holda kiritilgan parol ekranda turib qolardi.
        setCurrent("");
        setPw("");
        setConfirm("");
      }
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response?.status;
      const detail =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? "";
      setError(
        status === 400
          ? detail || "Parolni o'zgartirib bo'lmadi."
          : "Parolni o'zgartirib bo'lmadi. Qayta urinib ko'ring.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  const idp = gated ? "init" : "self";

  return (
    <div
      className={cn(
        "space-y-4",
        gated &&
          "rounded-md border border-amber-300 bg-amber-50 p-4 dark:border-amber-500/40 dark:bg-amber-500/10",
      )}
      data-testid={gated ? "initial-password-form" : "self-password-form"}
    >
      {gated ? (
        <div>
          <p className="font-medium text-amber-900 dark:text-amber-300">
            🔑 Parolingizni o&apos;zgartiring
          </p>
          <p className="mt-1 text-sm text-amber-800/80 dark:text-amber-200/70">
            Hisobingiz hammaga umumiy bo&apos;lgan dastlabki parol bilan yaratilgan.
            Xavfsizlik uchun o&apos;zingizga tegishli yangi parol qo&apos;ying.
          </p>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">
          Yangi parol kamida {MIN_LENGTH} belgidan iborat bo&apos;lsin. Parol
          o&apos;zgargach ochiq seanslar yopilmaydi — qayta kirish shart emas.
        </p>
      )}

      {done && !gated && (
        <p
          className="rounded-md border border-green-300 bg-green-50 px-3 py-2 text-sm text-green-700 dark:border-green-500/40 dark:bg-green-500/10 dark:text-green-400"
          data-testid="pw-changed"
        >
          ✅ Parolingiz o&apos;zgartirildi. Keyingi safar yangi parol bilan kiring.
        </p>
      )}

      <form onSubmit={onSubmit} className="space-y-3">
        <div className="space-y-1.5">
          <Label htmlFor={`${idp}-cur-pw`}>Joriy parol</Label>
          <Input
            id={`${idp}-cur-pw`}
            type="password"
            autoComplete="current-password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idp}-new-pw`}>Yangi parol (kamida {MIN_LENGTH} belgi)</Label>
          <Input
            id={`${idp}-new-pw`}
            type="password"
            autoComplete="new-password"
            value={pw}
            onChange={(e) => setPw(e.target.value)}
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor={`${idp}-confirm-pw`}>Yangi parolni tasdiqlang</Label>
          <Input
            id={`${idp}-confirm-pw`}
            type="password"
            autoComplete="new-password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
          />
        </div>

        {error && <p className="text-sm text-red-600">{error}</p>}

        <Button
          type="submit"
          disabled={
            submitting || current.length === 0 || pw.length < MIN_LENGTH || pw !== confirm
          }
        >
          {submitting ? "Saqlanmoqda..." : "Parolni saqlash"}
        </Button>
      </form>
    </div>
  );
}
