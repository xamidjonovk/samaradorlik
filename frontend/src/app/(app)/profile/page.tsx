"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MSIcon } from "@/components/ui/ms-icon";
import { districtsApi, taskSourcesApi, usersApi } from "@hokimiyat/shared/api";
import type { District, Gender, TaskSource, User } from "@hokimiyat/shared/types";
import { useToast } from "@/hooks/use-toast";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import TelegramLinkPanel from "@/components/TelegramLinkPanel";
import ChangePasswordCard from "@/components/ChangePasswordCard";
import PerformanceTab from "./PerformanceTab";
import { InitiativeKpiWidget } from "./InitiativeKpiWidget";
import { useImpersonation } from "@/hooks/use-impersonation";

const ROLE_LABELS: Record<string, string> = {
  super_admin: "Super admin",
  rahbar: "Rahbar",
  bolim_boshlighi: "Bo'lim boshlig'i",
  reviewer: "Reviewer",
  xodim: "Xodim",
  kuzatuvchi: "Kuzatuvchi",
};

const GENDER_LABELS: Record<Gender, string> = {
  male: "Erkak",
  female: "Ayol",
};

const AVATAR_MAX_BYTES = 5 * 1024 * 1024;
const AVATAR_TYPES = ["image/jpeg", "image/png", "image/webp"];

function initials(name: string): string {
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");
}

export default function ProfilePage() {
  const qc = useQueryClient();
  const { toast } = useToast();
  const fileRef = useRef<HTMLInputElement>(null);

  const { data: me, isLoading } = useQuery<User>({
    queryKey: ["users", "me"],
    queryFn: async () => (await usersApi.me()).data,
  });

  const { data: districts } = useQuery<District[]>({
    queryKey: ["districts"],
    queryFn: async () => (await districtsApi.list()).data,
  });
  const { data: taskSources } = useQuery<TaskSource[]>({
    queryKey: ["task-sources"],
    queryFn: () => taskSourcesApi.list().then((response) => response.data as TaskSource[]),
  });

  // Editable form state — seeded once the profile loads.
  const [fullName, setFullName] = useState("");
  const [birthDate, setBirthDate] = useState("");
  const [gender, setGender] = useState<Gender | "">("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [telegram, setTelegram] = useState("");
  const [districtId, setDistrictId] = useState("");
  const [addressLine, setAddressLine] = useState("");
  // User-owned role description. The admin-owned one is display-only.
  const [roleDescriptionSelf, setRoleDescriptionSelf] = useState("");
  const [defaultTaskSourceId, setDefaultTaskSourceId] = useState("");

  useEffect(() => {
    if (!me) return;
    setFullName(me.full_name ?? "");
    setBirthDate(me.birth_date ?? "");
    setGender((me.gender as Gender) ?? "");
    setPhone(me.phone ?? "");
    setEmail(me.email ?? "");
    setTelegram(me.telegram ?? "");
    setDistrictId(me.address_district_id ?? "");
    setAddressLine(me.address_line ?? "");
    setRoleDescriptionSelf(me.role_description_self ?? "");
    setDefaultTaskSourceId(me.default_task_source_id ?? "");
  }, [me]);

  const age = useMemo(() => {
    if (!birthDate) return null;
    const bd = new Date(birthDate);
    if (Number.isNaN(bd.getTime())) return null;
    const now = new Date();
    let a = now.getFullYear() - bd.getFullYear();
    const m = now.getMonth() - bd.getMonth();
    if (m < 0 || (m === 0 && now.getDate() < bd.getDate())) a--;
    return a;
  }, [birthDate]);

  const save = useMutation({
    mutationFn: () =>
      usersApi.updateMe({
        full_name: fullName.trim(),
        birth_date: birthDate || null,
        gender: gender || null,
        phone: phone.trim() || null,
        email: email.trim() || undefined,
        telegram: telegram.trim() || null,
        address_district_id: districtId || null,
        address_line: addressLine.trim() || null,
        role_description_self: roleDescriptionSelf.trim() || null,
        default_task_source_id: defaultTaskSourceId || null,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users", "me"] });
      toast({ title: "Saqlandi", description: "Profil yangilandi." });
    },
    onError: (err: any) => {
      toast({
        title: "Xato",
        description: err?.response?.data?.detail ?? err?.message ?? "Saqlab bo'lmadi",
        variant: "destructive",
      });
    },
  });

  const uploadAvatar = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      return usersApi.uploadAvatar(fd);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users", "me"] });
      toast({ title: "Rasm yangilandi" });
    },
    onError: (err: any) => {
      toast({
        title: "Xato",
        description: err?.response?.data?.detail ?? "Rasm yuklanmadi",
        variant: "destructive",
      });
    },
  });

  const removeAvatar = useMutation({
    mutationFn: () => usersApi.deleteAvatar(),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["users", "me"] });
      toast({ title: "Rasm o'chirildi" });
    },
  });

  function onPickFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // allow re-selecting the same file
    if (!file) return;
    if (!AVATAR_TYPES.includes(file.type)) {
      toast({ title: "Xato", description: "Faqat JPEG, PNG yoki WebP", variant: "destructive" });
      return;
    }
    if (file.size > AVATAR_MAX_BYTES) {
      toast({ title: "Xato", description: "Rasm hajmi 5MB dan oshmasligi kerak", variant: "destructive" });
      return;
    }
    uploadAvatar.mutate(file);
  }

  if (isLoading || !me) {
    return (
      <div className="mx-auto max-w-3xl p-6 space-y-4">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Mening profilim</h1>
        <p className="text-sm text-muted-foreground">
          Hisobingizni administrator yaratadi. Bu yerda faqat rasm, ism, yosh,
          jins va aloqa ma'lumotlarini o'zgartira olasiz.
        </p>
      </div>

      <Tabs defaultValue="profile">
        <TabsList>
          <TabsTrigger value="profile">Profil</TabsTrigger>
          <TabsTrigger value="performance">Samaradorlik</TabsTrigger>
          <TabsTrigger value="telegram">Telegram</TabsTrigger>
          <TabsTrigger value="security">Xavfsizlik</TabsTrigger>
        </TabsList>

        <TabsContent value="profile" className="space-y-6">
      {/* Avatar */}
      <Card>
        <CardHeader>
          <CardTitle>Profil rasmi</CardTitle>
        </CardHeader>
        <CardContent className="flex items-center gap-5">
          <div className="h-20 w-20 shrink-0 overflow-hidden rounded-full bg-muted flex items-center justify-center text-xl font-semibold text-muted-foreground">
            {me.avatar_url ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={me.avatar_url} alt="avatar" className="h-full w-full object-cover" />
            ) : (
              <span>{initials(me.full_name)}</span>
            )}
          </div>
          <div className="flex flex-col gap-2">
            <input
              ref={fileRef}
              type="file"
              accept={AVATAR_TYPES.join(",")}
              className="hidden"
              onChange={onPickFile}
            />
            <div className="flex gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => fileRef.current?.click()}
                disabled={uploadAvatar.isPending}
              >
                <MSIcon name="upload" className="mr-1" />
                Rasm yuklash
              </Button>
              {me.avatar_url && (
                <Button
                  type="button"
                  variant="ghost"
                  onClick={() => removeAvatar.mutate()}
                  disabled={removeAvatar.isPending}
                >
                  O'chirish
                </Button>
              )}
            </div>
            <p className="text-xs text-muted-foreground">JPEG, PNG yoki WebP. Maksimal 5MB.</p>
          </div>
        </CardContent>
      </Card>

      {/* Read-only account info */}
      <Card>
        <CardHeader>
          <CardTitle>Hisob ma'lumotlari</CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
          <div>
            <span className="text-muted-foreground">Login</span>
            <div className="font-medium">@{me.username}</div>
          </div>
          <div>
            <span className="text-muted-foreground">Rol</span>
            <div className="font-medium">{ROLE_LABELS[me.role] ?? me.role}</div>
          </div>
          {me.job_title && (
            <div>
              <span className="text-muted-foreground">Lavozim</span>
              <div className="font-medium">{me.job_title}</div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Editable fields */}
      <Card>
        <CardHeader>
          <CardTitle>Shaxsiy ma'lumotlar</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="full_name">F.I.O.</Label>
            <Input id="full_name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label htmlFor="birth_date">Tug'ilgan sana</Label>
              <Input
                id="birth_date"
                type="date"
                value={birthDate}
                onChange={(e) => setBirthDate(e.target.value)}
              />
              {age !== null && (
                <p className="text-xs text-muted-foreground">Yosh: {age}</p>
              )}
            </div>
            <div className="space-y-2">
              <Label>Jins</Label>
              <Select value={gender} onValueChange={(v) => setGender(v as Gender)}>
                <SelectTrigger>
                  <SelectValue placeholder="Tanlang" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="male">{GENDER_LABELS.male}</SelectItem>
                  <SelectItem value="female">{GENDER_LABELS.female}</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Contacts */}
      <Card>
        <CardHeader>
          <CardTitle>Aloqa ma'lumotlari</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label htmlFor="phone">Telefon</Label>
              <Input
                id="phone"
                value={phone}
                placeholder="+998..."
                onChange={(e) => setPhone(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="telegram">Telegram</Label>
            <Input
              id="telegram"
              value={telegram}
              placeholder="@username"
              onChange={(e) => setTelegram(e.target.value)}
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label>Tuman</Label>
              <Select value={districtId} onValueChange={setDistrictId}>
                <SelectTrigger>
                  <SelectValue placeholder="Tumanni tanlang" />
                </SelectTrigger>
                <SelectContent>
                  {(districts ?? []).map((d) => (
                    <SelectItem key={d.id} value={d.id}>
                      {d.name_uz}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="address_line">Manzil</Label>
              <Input
                id="address_line"
                value={addressLine}
                placeholder="Ko'cha, uy"
                onChange={(e) => setAddressLine(e.target.value)}
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label>Yaratiladigan topshiriqlar uchun standart manbaa</Label>
            <Select value={defaultTaskSourceId || "none"} onValueChange={(value) => setDefaultTaskSourceId(value === "none" ? "" : value)}>
              <SelectTrigger>
                <SelectValue placeholder="Manbaa tanlanmagan" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="none">Tanlanmagan</SelectItem>
                {(taskSources ?? []).map((source) => (
                  <SelectItem key={source.id} value={source.id}>{source.name}</SelectItem>
                ))}
              </SelectContent>
            </Select>
            <p className="text-muted-foreground text-xs">Yangi topshiriqda bu manbaa oldindan tanlanadi.</p>
          </div>

          <div className="space-y-2">
            <Label>Vazifa tavsifi (rahbariyat belgilagan)</Label>
            <Textarea
              value={me.role_description ?? ""}
              rows={3}
              readOnly
              disabled
              className="bg-muted"
            />
            <p className="text-muted-foreground text-xs">
              Bu tavsifni faqat administrator o&apos;zgartiradi.
            </p>
          </div>

          <div className="space-y-2">
            <Label htmlFor="role_description_self">Qo&apos;shimcha vazifa tavsifi</Label>
            <Textarea
              id="role_description_self"
              value={roleDescriptionSelf}
              rows={3}
              maxLength={2000}
              placeholder="Masalan: Tender komissiyasi a'zosi"
              onChange={(e) => setRoleDescriptionSelf(e.target.value)}
            />
            <p className="text-muted-foreground text-xs">
              O&apos;zingiz qo&apos;shgan mas&apos;uliyatlar. AI topshiriq
              bajaruvchisini tanlashda hisobga oladi.
            </p>
          </div>
        </CardContent>
      </Card>

      <div className="flex justify-end">
        <Button onClick={() => save.mutate()} disabled={save.isPending || !fullName.trim()}>
          {save.isPending ? "Saqlanmoqda..." : "Saqlash"}
        </Button>
      </div>
        </TabsContent>

        <TabsContent value="performance" className="space-y-6">
          <PerformanceTab />
          {me.id && <InitiativeKpiWidget userId={me.id} />}
        </TabsContent>

        {/* samaradorlik-47k: link/relink entry — same panel as the
            first-login gate, so both paths behave identically. */}
        <TabsContent value="telegram" className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Telegramni bog&apos;lash</CardTitle>
            </CardHeader>
            <CardContent>
              <TelegramLinkPanel description="Vazifalar bo'yicha bildirishnomalarni Telegram orqali olish uchun hisobingizni bog'lang." />
            </CardContent>
          </Card>
        </TabsContent>

        {/* Parolni o'zgartirish — /link-telegram dagi bilan bitta komponent va
            bitta endpoint, faqat bu yerda har doim ochiq turadi. */}
        <TabsContent value="security" className="space-y-6">
          <ImpersonationCard impersonator={me?.impersonator ?? null} />

          <Card>
            <CardHeader>
              <CardTitle>Parolni o&apos;zgartirish</CardTitle>
            </CardHeader>
            <CardContent>
              <ChangePasswordCard mode="always" />
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}

/**
 * Impersonatsiya seansini tugatish — «Xavfsizlik» bo'limida.
 * Oddiy seansda hech narsa ko'rsatmaydi.
 */
function ImpersonationCard({
  impersonator,
}: {
  impersonator: { full_name: string; username: string } | null;
}) {
  const { isImpersonating, stop, stopping } = useImpersonation();
  if (!impersonator || !isImpersonating) return null;

  return (
    <Card className="border-[#f5c518] bg-[#fff9e6]">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-[#5c4800]">
          <MSIcon name="switch_account" className="h-5 w-5" />
          Impersonatsiya seansi
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <p className="text-sm text-[#5c4800]">
          Bu seansni{" "}
          <span className="font-semibold">{impersonator.full_name}</span> (
          {impersonator.username}) boshqaryapti. Tugatganingizdan so&apos;ng
          o&apos;z hisobingizga qaytasiz.
        </p>
        <Button onClick={stop} disabled={stopping}>
          {stopping ? "Tugatilmoqda..." : "Impersonatsiyani tugatish"}
        </Button>
      </CardContent>
    </Card>
  );
}
