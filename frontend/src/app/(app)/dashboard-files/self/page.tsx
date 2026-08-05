"use client";

/**
 * «Rahbar dashboardiga» — xodim o'ziga o'zi hisobot topshirig'ini yaratadi.
 *
 * Ilgari dashboardga ma'lumot chiqarishning yagona yo'li admin topshiriq
 * biriktirishi edi. Bu sahifa o'sha formaning xodimga tegishli qismini
 * beradi: mas'ul har doim shu foydalanuvchining o'zi.
 *
 * Ikkita saqlash yo'li bor:
 *   • «Topshiriqni saqlash» — topshiriq yaratiladi, fayl esa keyin
 *     «Mening topshiriqlarim» da yuklanadi (davriy hisobot uchun);
 *   • «Dashboardga chiqarish» — shu yerdagi Excel darhol ijro sifatida
 *     qabul qilinadi, xulosa yoziladi va tasdiqlanadi, ya'ni hisobot
 *     dashboardda shu zahoti paydo bo'ladi. Sarlavha topshiriq nomidan
 *     olinadi.
 */

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { dashboardFilesApi } from "@hokimiyat/shared/api";
import type {
  DashboardItem,
  DashboardItemCategory,
  DashboardPeriod,
  ReportDashboardSpec,
} from "@hokimiyat/shared/types";

import DashboardSpecEditor, {
  isSpecEmpty,
} from "@/components/reports/DashboardSpecEditor";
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
import { Textarea } from "@/components/ui/textarea";

const PERIODS: { value: DashboardPeriod; label: string }[] = [
  { value: "daily", label: "Har kuni" },
  { value: "weekly", label: "Har hafta" },
  { value: "monthly", label: "Har oy" },
  { value: "quarterly", label: "Har chorak" },
];

//: Radix Select bo'sh qiymatni ushlay olmaydi — «kategoriyasiz» uchun belgi.
const NO_CATEGORY = "__none__";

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
  const [promptText, setPromptText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [spec, setSpec] = useState<ReportDashboardSpec | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const { data: categories } = useQuery({
    queryKey: ["dashboard-file-categories"],
    queryFn: () =>
      dashboardFilesApi
        .listCategories()
        .then((r) => r.data as DashboardItemCategory[]),
  });

  const save = useMutation({
    mutationFn: (publish: boolean) => {
      const fd = new FormData();
      fd.append("title", title.trim());
      fd.append("period", period);
      fd.append("prompt_text", promptText.trim());
      if (categoryId !== NO_CATEGORY) fd.append("category_id", categoryId);
      if (file) fd.append("template", file);
      // Bo'sh ta'rif yuborilmaydi: u holda backend AI bilan o'zi tuzadi.
      if (!isSpecEmpty(spec)) fd.append("dashboard_spec", JSON.stringify(spec));
      if (publish) fd.append("publish", "true");
      return dashboardFilesApi
        .createOwnItem(fd)
        .then((r) => ({ item: r.data as DashboardItem, publish }));
    },
    onSuccess: ({ publish }) => {
      setErr(null);
      qc.invalidateQueries({ queryKey: ["dashboard-items"] });
      if (publish) {
        qc.invalidateQueries({ queryKey: ["dashboard-tickets"] });
        qc.invalidateQueries({ queryKey: ["dashboard-ticket-categories"] });
        setDone("Hisobot dashboardga chiqarildi.");
      } else {
        setDone("Topshiriq yaratildi — endi «Mening topshiriqlarim» da fayl yuklaysiz.");
      }
    },
    onError: (e: unknown) => {
      setDone(null);
      setErr(errorDetail(e));
    },
  });

  const valid = Boolean(title.trim() && promptText.trim());
  const busy = save.isPending;

  const reset = () => {
    setTitle("");
    setCategoryId(NO_CATEGORY);
    setPeriod("monthly");
    setPromptText("");
    setFile(null);
    setSpec(null);
    setDone(null);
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
            O&apos;zingizga hisobot topshirig&apos;ini yarating — Excel va prompt
            bo&apos;yicha dashboard shakllanadi
          </p>
        </div>
      </div>

      {done ? (
        <Card>
          <CardContent className="p-6 space-y-3 text-center">
            <MSIcon
              name="check_circle"
              className="h-8 w-8 mx-auto text-emerald-600"
            />
            <p className="text-sm">{done}</p>
            <div className="flex gap-2 justify-center flex-wrap">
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
              <Select value={categoryId} onValueChange={setCategoryId}>
                <SelectTrigger>
                  <SelectValue placeholder="Kategoriya (ixtiyoriy)" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={NO_CATEGORY}>Kategoriyasiz</SelectItem>
                  {(categories ?? []).map((c) => (
                    <SelectItem key={c.id} value={c.id}>
                      {c.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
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
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="self-prompt">Prompt matni</Label>
              <Textarea
                id="self-prompt"
                rows={4}
                value={promptText}
                onChange={(e) => setPromptText(e.target.value)}
                placeholder="Dashboardda qaysi ko'rsatkichlar va diagrammalar bo'lishini yozing"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="self-file">Excel fayl</Label>
              <Input
                id="self-file"
                ref={fileRef}
                type="file"
                accept=".xlsx,.xls"
                onChange={(e) => {
                  setFile(e.target.files?.[0] ?? null);
                  // Yangi fayl — eski ta'rif boshqa ustunlarga tegishli
                  // bo'lishi mumkin.
                  setSpec(null);
                }}
              />
              <p className="text-[11px] text-muted-foreground">
                «Dashboardga chiqarish» uchun shart. Shu fayl ham shablon, ham
                birinchi hisobot bo&apos;lib qoladi.
              </p>
            </div>

            <DashboardSpecEditor
              file={file}
              promptText={promptText}
              title={title}
              spec={spec}
              onSpecChange={setSpec}
            />

            {err && <p className="text-xs text-destructive">{err}</p>}
            {busy && (
              <p className="text-[11px] text-muted-foreground">
                AI javobi bir necha o&apos;n soniya olishi mumkin — sahifani
                yopmang
              </p>
            )}

            <div className="flex gap-2 flex-wrap border-t pt-3">
              <Button
                disabled={!valid || !file || busy}
                onClick={() => save.mutate(true)}
              >
                <MSIcon name="rocket_launch" className="h-4 w-4 mr-1" />
                {busy ? "Bajarilmoqda..." : "Dashboardga chiqarish"}
              </Button>
              <Button
                variant="outline"
                disabled={!valid || busy}
                onClick={() => save.mutate(false)}
              >
                Topshiriqni saqlash
              </Button>
            </div>
            <p className="text-[11px] text-muted-foreground">
              «Dashboardga chiqarish» — yuklangan fayl shu zahoti topshiriq
              ijrosi sifatida qabul qilinadi va tasdiqlanadi.
            </p>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
