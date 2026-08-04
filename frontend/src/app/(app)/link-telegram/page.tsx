"use client";

/**
 * First-login Telegram linking gate (samaradorlik-47k.4 / TG-4).
 *
 * Lives under (app) rather than (auth) because both link endpoints are
 * authenticated — the user is fully logged in by the time they land here.
 * Skippable: linking is not a hard blocker in phase 1, so the user can defer
 * and finish later from Profil → Telegram.
 */

import { useRouter } from "next/navigation";
import { dismissTelegramPrompt } from "@/lib/auth";
import TelegramLinkPanel from "@/components/TelegramLinkPanel";
import ChangePasswordCard from "@/components/ChangePasswordCard";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

export default function LinkTelegramPage() {
  const router = useRouter();

  return (
    <div className="mx-auto max-w-xl py-8">
      <Card>
        <CardHeader>
          <CardTitle>Telegram hisobingizni bog&apos;lang</CardTitle>
          <CardDescription>
            Vazifalar bo&apos;yicha bildirishnomalarni Telegram orqali olish uchun
            hisobingizni bog&apos;lang.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          {/* Dastlabki umumiy parol bilan yurgan xodimga — shu yerda, chunki
              birinchi kirishda ko'rinadigan yagona sahifa shu. O'zgartirgan
              bo'lsa komponentning o'zi hech narsa chizmaydi. */}
          <ChangePasswordCard mode="initial" />

          <TelegramLinkPanel
            onLinked={() => {
              // Linked now, so the (app) gate will not fire again; the flag is
              // still set to cover the window before /users/me is re-read.
              dismissTelegramPrompt();
              // Give the success state a beat to render before moving on.
              setTimeout(() => router.push("/dashboard"), 1200);
            }}
          />
          <div className="border-t pt-4">
            <Button
              variant="ghost"
              onClick={() => {
                // Suppress the gate for the rest of this browser session —
                // without it the (app) guard would bounce the user straight
                // back here on the next full load (samaradorlik-qdt.2).
                dismissTelegramPrompt();
                router.push("/dashboard");
              }}
            >
              Keyinroq
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
