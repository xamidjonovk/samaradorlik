"use client";
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { adminApi } from "@hokimiyat/shared/api";
import type { TokenPolicy } from "@hokimiyat/shared/types";
import { useAuthStore } from "@/store/authStore";
import { useHasPermission } from "@/hooks/use-permissions";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { MSIcon } from "@/components/ui/ms-icon";
import { useToast } from "@/hooks/use-toast";

// Clamp helper — mirrors backend TokenPolicyUpdate Field(ge/le) guardrails so
// the UI rejects out-of-range values before the request round-trips.
const LIMITS = {
  access_token_ttl_min: { min: 5, max: 1440 },
  refresh_token_ttl_days: { min: 1, max: 365 },
  mobile_refresh_ttl_days: { min: 1, max: 365 },
} as const;

function formatDateTime(iso?: string | null) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("uz-UZ", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function humanAccess(min: number): string {
  if (min < 60) return `${min} daqiqa`;
  const h = Math.floor(min / 60);
  const rem = min % 60;
  return rem ? `${h} soat ${rem} daqiqa` : `${h} soat`;
}

export default function AdminTokenPolicyPage() {
  const qc = useQueryClient();
  const { toast } = useToast();
  const user = useAuthStore((s) => s.user);
  // Deny-by-default: hook returns false while loading. super_admin always passes
  // via the server escape hatch (matches the /admin/permissions gate).
  const hasPermission = useHasPermission("admin:settings");
  const allowed = hasPermission || user?.role === "super_admin";

  const { data: policy, isLoading } = useQuery({
    queryKey: ["admin", "token-policy"],
    enabled: allowed,
    queryFn: () =>
      adminApi.getTokenPolicy().then((r) => r.data as TokenPolicy),
  });

  // Local editable form state, seeded from the fetched policy.
  const [access, setAccess] = useState<number>(60);
  const [refresh, setRefresh] = useState<number>(30);
  const [mobileRefresh, setMobileRefresh] = useState<number>(90);

  useEffect(() => {
    if (policy) {
      setAccess(policy.access_token_ttl_min);
      setRefresh(policy.refresh_token_ttl_days);
      setMobileRefresh(policy.mobile_refresh_ttl_days);
    }
  }, [policy]);

  const mutation = useMutation({
    mutationFn: () =>
      adminApi
        .updateTokenPolicy({
          access_token_ttl_min: access,
          refresh_token_ttl_days: refresh,
          mobile_refresh_ttl_days: mobileRefresh,
        })
        .then((r) => r.data as TokenPolicy),
    onSuccess: (data) => {
      qc.setQueryData(["admin", "token-policy"], data);
      toast({
        title: "Saqlandi",
        description:
          "Token muddatlari yangilandi. Yangi login/refresh'da kuchga kiradi.",
      });
    },
    onError: (err: unknown) => {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail ?? "Saqlashda xatolik";
      toast({ title: "Xatolik", description: String(msg), variant: "destructive" });
    },
  });

  const inRange = (
    v: number,
    key: keyof typeof LIMITS,
  ) => v >= LIMITS[key].min && v <= LIMITS[key].max;

  const dirty =
    policy != null &&
    (access !== policy.access_token_ttl_min ||
      refresh !== policy.refresh_token_ttl_days ||
      mobileRefresh !== policy.mobile_refresh_ttl_days);

  const valid =
    inRange(access, "access_token_ttl_min") &&
    inRange(refresh, "refresh_token_ttl_days") &&
    inRange(mobileRefresh, "mobile_refresh_ttl_days");

  if (!allowed) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="text-center space-y-2">
          <p className="text-lg font-semibold">Ruxsat yo&apos;q</p>
          <p className="text-sm text-muted-foreground">
            Sizda bu sahifani ko&apos;rish uchun ruxsat mavjud emas.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4 max-w-2xl">
      <div className="flex items-center gap-2">
        <Link
          href="/admin"
          className="text-muted-foreground hover:text-foreground"
        >
          <MSIcon name="arrow_back" className="h-5 w-5" />
        </Link>
        <div>
          <h1 className="text-xl sm:text-2xl font-bold">
            Token muddatlari (TTL)
          </h1>
          <p className="text-xs text-muted-foreground">
            Sessiya tokenlari amal qilish muddati — access va refresh
          </p>
        </div>
      </div>

      {isLoading || !policy ? (
        <Card className="p-4 space-y-4">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </Card>
      ) : (
        <>
          <Card className="p-4 sm:p-6 space-y-5">
            {/* Access token */}
            <div className="space-y-1.5">
              <Label htmlFor="access">Access token (daqiqa)</Label>
              <Input
                id="access"
                type="number"
                min={LIMITS.access_token_ttl_min.min}
                max={LIMITS.access_token_ttl_min.max}
                value={access}
                onChange={(e) => setAccess(Number(e.target.value))}
              />
              <p className="text-xs text-muted-foreground">
                Har bir so'rovda ishlatiladigan qisqa muddatli token.
                Joriy: {humanAccess(access)}. Ruxsat: 5–1440 daqiqa.
              </p>
            </div>

            {/* Web refresh */}
            <div className="space-y-1.5">
              <Label htmlFor="refresh">Refresh token — web (kun)</Label>
              <Input
                id="refresh"
                type="number"
                min={LIMITS.refresh_token_ttl_days.min}
                max={LIMITS.refresh_token_ttl_days.max}
                value={refresh}
                onChange={(e) => setRefresh(Number(e.target.value))}
              />
              <p className="text-xs text-muted-foreground">
                Brauzer sessiyasini uzaytirish muddati. Ruxsat: 1–365 kun.
              </p>
            </div>

            {/* Mobile refresh */}
            <div className="space-y-1.5">
              <Label htmlFor="mobile">Refresh token — mobil (kun)</Label>
              <Input
                id="mobile"
                type="number"
                min={LIMITS.mobile_refresh_ttl_days.min}
                max={LIMITS.mobile_refresh_ttl_days.max}
                value={mobileRefresh}
                onChange={(e) => setMobileRefresh(Number(e.target.value))}
              />
              <p className="text-xs text-muted-foreground">
                Mobil ilova uchun uzunroq sessiya. Ruxsat: 1–365 kun.
              </p>
            </div>

            {!valid && (
              <p className="text-xs text-destructive">
                Qiymatlar ruxsat etilgan oraliqda bo'lishi kerak (access 5–1440
                daqiqa, refresh 1–365 kun).
              </p>
            )}
            <div className="flex items-center justify-between pt-2 border-t">
              <span className="text-xs text-muted-foreground">
                Oxirgi o'zgartirish: {formatDateTime(policy.updated_at)}
              </span>
              <Button
                onClick={() => mutation.mutate()}
                disabled={!dirty || !valid || mutation.isPending}
              >
                {mutation.isPending ? "Saqlanmoqda…" : "Saqlash"}
              </Button>
            </div>
          </Card>

          {/* Read-only context: fixed security-token lifetimes. */}
          <Card className="p-4 sm:p-6 space-y-3 bg-muted/30">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <MSIcon name="lock" className="h-4 w-4 text-muted-foreground" />
              Qat'iy belgilangan (o'zgartirib bo'lmaydi)
            </div>
            <div className="grid grid-cols-2 gap-3 text-sm">
              <div>
                <p className="text-muted-foreground text-xs">
                  Bootstrap (2FA sozlash)
                </p>
                <p className="font-medium">{policy.bootstrap_ttl_min} daqiqa</p>
              </div>
              <div>
                <p className="text-muted-foreground text-xs">
                  Parol almashtirish
                </p>
                <p className="font-medium">
                  {policy.password_change_ttl_min} daqiqa
                </p>
              </div>
            </div>
            <p className="text-xs text-muted-foreground">
              Bu qisqa muddatli xavfsizlik tokenlari xavfsizlik sabablarga
              ko'ra qat'iy belgilangan.
            </p>
          </Card>

          <Card className="p-3 flex items-start gap-2 text-xs text-muted-foreground">
            <MSIcon name="info" className="h-4 w-4 shrink-0 mt-0.5" />
            <span>
              O'zgarishlar faqat yangi login yoki token yangilashda qo'llanadi.
              Mavjud tokenlar o'z muddati bilan qoladi. Foydalanuvchi
              sessiyasini darhol bekor qilish uchun{" "}
              <Link href="/admin/users" className="underline">
                Foydalanuvchilar
              </Link>{" "}
              bo'limidan foydalaning.
            </span>
          </Card>
        </>
      )}
    </div>
  );
}
