"use client";

/**
 * «Rahbar dashboardiga» — xodim o'ziga o'zi hisobot topshirig'ini yaratadi.
 *
 * Ilgari dashboardga ma'lumot chiqarishning yagona yo'li admin topshiriq
 * biriktirishi edi. Bu sahifa o'sha formaning xodimga tegishli qismini
 * beradi: mas'ul har doim shu foydalanuvchining o'zi.
 *
 * Oqim bitta va shu sahifada tugaydi:
 *   Excel yuklanadi -> topshiriq + birinchi hisobot bir vaqtda yaratiladi ->
 *   AYNAN SHU YERDA kataklar tanlanib dashboard yig'iladi.
 *
 * Tasdiqlash qadami YO'Q: shablonni admin emas, faylning EGASI yuklayapti,
 * shuning uchun «bu jadval faylga mos keldimi?» degan savolni unga berish
 * ortiqcha — backend `/items/self` da `confirmed_at` ni darhol qo'yadi.
 *
 * Dashboard egasining nomidan chiqadi: `assignee_id` ham, `author_id` ham
 * chaqiruvchining o'zi (backend shunday yozadi).
 */

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { dashboardFilesApi } from "@hokimiyat/shared/api";
import type {
  DashboardItem,
  DashboardDeadlineSchedule,
  DashboardPeriod,
} from "@hokimiyat/shared/types";

import CategoryPicker, {
  NO_CATEGORY,
} from "@/components/reports/CategoryPicker";
import { SubmissionDashboardEditor } from "@/components/reports/SubmissionDashboardEditor";
import DeadlineScheduleFields, {
  DEFAULT_DEADLINE_SCHEDULE,
  deadlineSchedule,
} from "@/components/reports/DeadlineScheduleFields";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MSIcon } from "@/components/ui/ms-icon";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

const PERIODS: { value: DashboardPeriod; label: string }[] = [
  { value: "daily", label: "Har kuni" },
  { value: "weekly", label: "Har hafta" },
  { value: "monthly", label: "Har oy" },
  { value: "quarterly", label: "Har chorak" },
];

function errorDetail(e: unknown): string {
  return (
    (e as { response?: { data?: { detail?: string } } })?.response?.data
      ?.detail ?? "Xatolik yuz berdi"
  );
}

export default function SelfDashboardItemPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);

  const [title, setTitle] = useState("");
  const [categoryId, setCategoryId] = useState(NO_CATEGORY);
  const [period, setPeriod] = useState<DashboardPeriod>("monthly");
  const [schedule, setSchedule] = useState<DashboardDeadlineSchedule>(
    deadlineSchedule(DEFAULT_DEADLINE_SCHEDULE),
  );
  const [file, setFile] = useState<File | null>(null);
  const [err, setErr] = useState<string | null>(null);
  //: Yaratilgandan keyin builder shu itemga qarab ochiladi. `null` — hali
  //: yaratilmagan, ya'ni ekranda forma turadi.
  const [created, setCreated] = useState<DashboardItem | null>(null);
  const [savedAt, setSavedAt] = useState<string | null>(null);
  //: Saqlash yetmaydi: dashboard kartochkasi faqat TASDIQLANGAN yuklamadan
  //: quriladi (`/tickets` -> `approved_tickets`). Shuning uchun yig'ib
  //: bo'lgach shu yerdayoq tasdiqlanadi.
  const [approved, setApproved] = useState(false);
  const approve = useMutation({
    mutationFn: () => dashboardFilesApi.approve(created!.latest!.id),
    onSuccess: () => {
      setApproved(true);
      setErr(null);
      qc.invalidateQueries({ queryKey: ["dashboard-tickets"] });
      qc.invalidateQueries({ queryKey: ["dashboard-items"] });
    },
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  const save = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("title", title.trim());
      fd.append("period", period);
      fd.append("deadline_schedule", JSON.stringify(schedule));
      if (categoryId !== NO_CATEGORY) fd.append("category_id", categoryId);
      // The field is "file", not "template": /items/self takes ONE upload that
      // serves as both the template and the first report.
      if (file) fd.append("file", file);
      return dashboardFilesApi
        .createOwnItem(fd)
        .then((r) => r.data as DashboardItem);
    },
    onSuccess: (item) => {
      setErr(null);
      qc.invalidateQueries({ queryKey: ["dashboard-items"] });
      // Boshqa sahifaga yubormaymiz: ko'rsatkichlarni AYNAN shu yerda,
      // hozirgina yuklangan fayl ustida tanlash kerak.
      setCreated(item);
    },
    onError: (e: unknown) => {
      setErr(errorDetail(e));
    },
  });

  // The file is mandatory: it is the template the item is confirmed against
  // and the first report in one.
  const valid = Boolean(title.trim()) && Boolean(file);
  const busy = save.isPending;

  const reset = () => {
    setTitle("");
    setCategoryId(NO_CATEGORY);
    setPeriod("monthly");
    setSchedule(deadlineSchedule(DEFAULT_DEADLINE_SCHEDULE));
    setFile(null);
    setCreated(null);
    setSavedAt(null);
    setErr(null);
    if (fileRef.current) fileRef.current.value = "";
  };

  return (
    <div className="p-4 sm:p-6 space-y-4 max-w-5xl">
      <div className="flex items-center gap-2 flex-wrap">
        <Link href="/dashboard-files">
          <Button variant="ghost" size="icon" aria-label="Orqaga">
            <MSIcon name="arrow_back" className="h-4 w-4" />
          </Button>
        </Link>
        <div className="flex-1 min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold">Rahbar dashboardiga</h1>
          <p className="text-xs text-muted-foreground">
            Excel faylni yuklang va shu yerda kataklarni tanlab dashboard
            ko&apos;rsatkichlarini chiqaring — hisobot sizning nomingizdan turadi
          </p>
        </div>
      </div>

      {created ? (
        <Card>
          <CardContent className="p-4 space-y-3">
            <div className="flex items-center gap-2 rounded-[8px] bg-emerald-50 px-3 py-2 text-xs text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200">
              <MSIcon name="check_circle" className="h-4 w-4 shrink-0" />
              <span>
                «{created.title}» yaratildi va fayl qabul qilindi. Endi
                kataklarni tanlab ko&apos;rsatkichlarni chiqaring.
              </span>
            </div>

            {/* Tasdiqlash qadami yo'q — fayl egasining o'zi yuklagan, shuning
                uchun to'g'ridan-to'g'ri yig'ishga o'tiladi. */}
            {created.latest ? (
              <SubmissionDashboardEditor
                submissionId={created.latest.id}
                itemId={created.id}
                initialSpec={
                  (created.latest.dashboard_spec as never) ?? null
                }
                onSaved={() =>
                  setSavedAt(
                    new Date().toLocaleTimeString("uz-UZ", {
                      hour: "2-digit",
                      minute: "2-digit",
                    }),
                  )
                }
                // Bir bosishda: ta'rif saqlanadi, so'ng hisobot tasdiqlanib
                // rahbar dashboardiga chiqadi. Tasdiqlash SAQLANGAN hisobni
                // chop etgani uchun ikkisi ajralmasligi kerak.
                primaryAction={
                  approved
                    ? undefined
                    : {
                        label: "Dashboardga chiqarish",
                        pendingLabel: "Chiqarilmoqda…",
                        icon: "rocket_launch",
                        run: async () => {
                          await approve.mutateAsync();
                        },
                      }
                }
              />
            ) : (
              <p className="text-xs text-destructive">
                Yuklama topilmadi — «Mening topshiriqlarim» dan davom eting.
              </p>
            )}

            <p className="text-[11px] text-muted-foreground">
              {savedAt
                ? `Saqlandi (${savedAt}). Keyingi safar shu topshiriqqa yangi fayl yuklasangiz, dashboard aynan shu ko'rinishda qayta hisoblanadi.`
                : "Kataklarni tanlang, so'ng «Dashboardga chiqarish» ni bosing."}
            </p>

            {approved && (
              <div className="flex items-center gap-1.5 border-t pt-3 text-xs text-emerald-600 dark:text-emerald-400">
                <MSIcon name="check_circle" className="h-4 w-4" />
                Tasdiqlandi — rahbar dashboardida sizning nomingizdan ko&apos;rinadi
              </div>
            )}

            <div className="flex gap-2 flex-wrap border-t pt-3">
              <Button variant="outline" onClick={reset}>
                <MSIcon name="add" className="h-4 w-4 mr-1" />
                Yana bitta
              </Button>
              <Button onClick={() => router.push("/dashboard-files")}>
                Topshiriqlarim
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="p-4 space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="self-title">Nomi</Label>
              <Input
                id="self-title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Masalan: Oylik savdo hisoboti"
              />
              <p className="text-[11px] text-muted-foreground">
                Dashboardda hisobot shu nom bilan turadi
              </p>
            </div>

            <div className="space-y-1.5">
              <Label>Kategoriya</Label>
              <CategoryPicker value={categoryId} onChange={setCategoryId} />
            </div>

            <div className="space-y-1.5">
              <Label>Davr</Label>
              <Select
                value={period}
                onValueChange={(v) => setPeriod(v as DashboardPeriod)}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {PERIODS.map((p) => (
                    <SelectItem key={p.value} value={p.value}>
                      {p.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <DeadlineScheduleFields
                period={period}
                value={schedule}
                onChange={setSchedule}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="self-file">Excel fayl</Label>
              <Input
                id="self-file"
                ref={fileRef}
                type="file"
                accept=".xlsx,.xls"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
              <p className="text-[11px] text-muted-foreground">
                Shu fayl ham shablon, ham birinchi hisobot bo&apos;ladi —
                tasdiqlash so&apos;ralmaydi, chunki fayl o&apos;zingizniki.
              </p>
            </div>

            {err && <p className="text-xs text-destructive">{err}</p>}

            <div className="flex gap-2 flex-wrap border-t pt-3">
              <Button disabled={!valid || busy} onClick={() => save.mutate()}>
                <MSIcon name="rocket_launch" className="h-4 w-4 mr-1" />
                {busy ? "Yuklanmoqda..." : "Yuklash va yig'ishni boshlash"}
              </Button>
            </div>
            <p className="text-[11px] text-muted-foreground">
              Yaratgandan keyin shu yerning o&apos;zida kataklarni tanlab
              dashboard yig&apos;asiz — tasdiqlash so&apos;ralmaydi.
            </p>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
