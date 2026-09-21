"use client";
import { useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { dashboardFilesApi } from "@hokimiyat/shared/api";
import type {
  DashboardItem,
  DashboardPeriod,
  DashboardSubmission,
} from "@hokimiyat/shared/types";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MSIcon } from "@/components/ui/ms-icon";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import SubmissionDashboardEditor from "@/components/reports/SubmissionDashboardEditor";

const PERIOD_LABEL: Record<DashboardPeriod, string> = {
  daily: "Har kuni",
  weekly: "Har hafta",
  monthly: "Har oy",
  quarterly: "Har chorak",
};

function errorDetail(e: unknown): string {
  return (
    (e as { response?: { data?: { detail?: string } } })?.response?.data
      ?.detail ?? "Xatolik yuz berdi"
  );
}

export default function DashboardFilesPage() {
  const { data: items, isLoading } = useQuery({
    queryKey: ["dashboard-items", "mine"],
    queryFn: () =>
      dashboardFilesApi.myItems().then((r) => r.data as DashboardItem[]),
  });

  return (
    // Dashboard tahrirlagichi endi kartaning ichida turadi — 3xl da
    // diagrammalar va mini jadvallar siqilib qolardi.
    <div className="p-4 sm:p-6 space-y-4 max-w-5xl">
      <div className="flex items-start gap-2 flex-wrap">
        <div className="flex-1 min-w-0">
          <h1 className="text-xl sm:text-2xl font-bold">Hisobotlar tahlili</h1>
          <p className="text-xs text-muted-foreground">
            Sizga biriktirilgan davriy hisobotlar — Excel yuklang, AI xulosa yozadi
          </p>
        </div>
        {/* O'ziga o'zi topshiriq yaratish — admin biriktirishini kutmasdan
            hisobotni rahbar dashboardiga chiqarish yo'li. */}
        <Link href="/dashboard-files/self">
          <Button size="sm">
            <MSIcon name="rocket_launch" className="h-4 w-4 mr-1" />
            Rahbar dashboardiga
          </Button>
        </Link>
      </div>

      {isLoading ? (
        <div className="space-y-2">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-24 w-full" />
          ))}
        </div>
      ) : (items ?? []).length === 0 ? (
        <Card className="p-8 text-center">
          <MSIcon
            name="upload_file"
            className="h-8 w-8 mx-auto text-muted-foreground mb-2"
          />
          <p className="text-sm text-muted-foreground">
            Sizga hali topshiriq biriktirilmagan
          </p>
        </Card>
      ) : (
        <div className="space-y-3">
          {(items ?? []).map((item) => (
            <ItemCard key={item.id} item={item} />
          ))}
        </div>
      )}
    </div>
  );
}

function ItemCard({ item }: { item: DashboardItem }) {
  const qc = useQueryClient();
  // Collapsed by default — the card is a one-line row until asked to open,
  // matching how the dashboard summaries expand.
  const [expanded, setExpanded] = useState(false);
  // Prompt matni juda uzun bo'lishi mumkin (o'nlab qator ko'rsatkichlar) va
  // kartaning qolgan qismini — fayl, xulosa, tugmalarni — pastga surib
  // yuboradi. Shuning uchun yopiq holatda ochiladi, ustidagi tugma bilan.
  const [promptOpen, setPromptOpen] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  // Submission being worked on: the current cycle's one, or whatever this
  // session just produced.
  const [draft, setDraft] = useState<DashboardSubmission | null>(
    item.latest ?? null,
  );

  const refresh = () => qc.invalidateQueries({ queryKey: ["dashboard-items"] });
  const approved = draft?.status === "approved";
  const toggle = () => setExpanded((v) => !v);

  return (
    <Card>
      <CardContent className="p-4 space-y-3">
        <div className="flex items-start gap-2">
          <button
            type="button"
            onClick={toggle}
            className="flex-1 min-w-0 text-left"
          >
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="font-semibold text-sm break-words">{item.title}</h2>
              <Badge variant="outline" className="text-[10px]">
                {PERIOD_LABEL[item.period]}
              </Badge>
              {item.category_name && (
                <Badge variant="secondary" className="text-[10px]">
                  {item.category_name}
                </Badge>
              )}
              {approved ? (
                <Badge className="text-[10px]">Tasdiqlangan</Badge>
              ) : draft ? (
                <Badge variant="outline" className="text-[10px]">
                  Tahrirlanmoqda
                </Badge>
              ) : (
                <Badge variant="destructive" className="text-[10px]">
                  Kutilmoqda
                </Badge>
              )}
            </div>
          </button>
          {item.has_template && <TemplateButton item={item} />}
          <Button
            size="icon"
            variant="ghost"
            className="h-8 w-8 shrink-0"
            aria-label={expanded ? "Yig'ish" : "Ochish"}
            onClick={toggle}
          >
            <MSIcon
              name={expanded ? "expand_less" : "expand_more"}
              className="h-4 w-4"
            />
          </Button>
        </div>

        {expanded && (
          <>
            {/* Topshiriq promti — dashboard AYNAN shundan quriladi, shuning
                uchun u tahrirlagichdan oldin, alohida ramkada turadi. */}
            {!formOpen && (
              <div className="rounded-md border bg-muted/25 p-3">
                <button
                  type="button"
                  onClick={() => setPromptOpen((v) => !v)}
                  aria-expanded={promptOpen}
                  className="flex w-full items-center gap-1.5 text-left"
                >
                  <span className="text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                    Topshiriq ko&apos;rsatmasi (prompt)
                  </span>
                  <MSIcon
                    name={promptOpen ? "expand_less" : "expand_more"}
                    className="h-4 w-4 shrink-0 text-muted-foreground"
                  />
                </button>

                {promptOpen ? (
                  <>
                    <p className="mt-1 whitespace-pre-wrap text-xs">
                      {item.prompt_text}
                    </p>
                    {draft?.user_prompt && (
                      <>
                        <p className="mb-1 mt-2.5 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                          Oxirgi yuklashdagi qo&apos;shimcha ko&apos;rsatma
                        </p>
                        <p className="whitespace-pre-wrap text-xs">
                          {draft.user_prompt}
                        </p>
                      </>
                    )}
                  </>
                ) : (
                  // Yopiq holatda bir qatorlik ko'rinish: promt borligini va
                  // taxminan nima haqida ekanini bildiradi, lekin joy egallamaydi.
                  <p className="mt-1 truncate text-xs text-muted-foreground">
                    {item.prompt_text}
                  </p>
                )}
              </div>
            )}

            {/* Oxirgi yuklangan fayl — «yangi fayl yuklash» tugmasi yonida
                turadi, shunda qaysi fayl ustida ishlanayotgani ko'rinadi. */}
            {draft && <LastFileRow submission={draft} />}

            {approved && draft?.summary_text && !formOpen && (
              <div className="rounded-md bg-muted/40 p-3">
                <p className="text-sm whitespace-pre-wrap">{draft.summary_text}</p>
              </div>
            )}

            {/* Yuklangan fayl bo'yicha HOZIR dashboardda nima turgani — va
                uni to'liq tahrirlash. Tasdiqlangan yuklamada ham ochiq:
                rahbar dashboardida chiqib turgan blokni to'g'rilashning
                yagona yo'li faylni qaytadan yuklash bo'lib qolgan edi. */}
            {draft && !formOpen && (
              <div className="space-y-2 border-t pt-3">
                <Label>Dashboard ko&apos;rinishi — tahrirlash mumkin</Label>
                <SubmissionDashboardEditor
                  key={draft.id}
                  submissionId={draft.id}
                  dashboard={draft.dashboard}
                  spec={draft.dashboard_spec}
                  onSaved={(patch) => {
                    setDraft({ ...draft, ...patch });
                    refresh();
                    // Rahbar dashboardidagi kartochka ham shu ta'rifni
                    // ko'rsatadi — keshi eskirmasin.
                    qc.invalidateQueries({ queryKey: ["dashboard-tickets"] });
                  }}
                />
              </div>
            )}

            {!formOpen ? (
              <Button
                size="sm"
                variant="outline"
                onClick={() => setFormOpen(true)}
              >
                <MSIcon name="upload_file" className="h-4 w-4 mr-1" />
                {approved
                  ? "Yangi fayl yuklash"
                  : draft
                    ? "Xulosani ochish"
                    : "To'ldirish"}
              </Button>
            ) : (
              <SubmitForm
                // Remount per submission: after an approved cycle the form must
                // start empty rather than prefilled from the frozen summary,
                // and a fresh analysis must replace what the fields hold.
                key={approved ? "new" : (draft?.id ?? "new")}
                item={item}
                // An approved summary cannot be edited — uploading again opens
                // a new submission, which is the point of the repeating period.
                draft={approved ? null : draft}
                onDraft={(s) => {
                  setDraft(s);
                  refresh();
                }}
                onApproved={(s) => {
                  setDraft(s);
                  setFormOpen(false);
                  refresh();
                  qc.invalidateQueries({ queryKey: ["dashboard-tickets"] });
                  qc.invalidateQueries({
                    queryKey: ["dashboard-ticket-categories"],
                  });
                }}
                onCancel={() => setFormOpen(false)}
              />
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

function fmtSize(bytes: number) {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function fmtWhen(iso?: string | null) {
  if (!iso) return "";
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()} ${pad(
    d.getHours(),
  )}:${pad(d.getMinutes())}`;
}

/** Oxirgi yuklangan Excel — nomi, hajmi, sanasi va yuklab olish tugmasi.
 *
 *  Dashboard raqamlari AYNAN shu fayldan chiqadi, shuning uchun tahrirlashdan
 *  oldin qaysi fayl ustida ishlanayotganini ko'rsatib turish kerak. */
function LastFileRow({ submission }: { submission: DashboardSubmission }) {
  const [busy, setBusy] = useState(false);

  const download = async () => {
    setBusy(true);
    try {
      const res = await dashboardFilesApi.downloadSubmissionFile(submission.id);
      const url = URL.createObjectURL(res.data as Blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = submission.filename;
      a.click();
      URL.revokeObjectURL(url);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex items-center gap-2 rounded-md border bg-muted/25 p-2.5">
      <MSIcon name="description" className="h-5 w-5 shrink-0 text-emerald-600" />
      <div className="min-w-0 flex-1">
        <p className="truncate text-xs font-medium" title={submission.filename}>
          {submission.filename}
        </p>
        <p className="text-[11px] text-muted-foreground">
          Oxirgi yuklangan fayl · {fmtSize(submission.size_bytes)}
          {submission.created_at ? ` · ${fmtWhen(submission.created_at)}` : ""}
        </p>
      </div>
      <Button
        size="sm"
        variant="ghost"
        className="shrink-0"
        disabled={busy}
        onClick={download}
      >
        <MSIcon name="download" className="h-4 w-4 mr-1" />
        Yuklab olish
      </Button>
    </div>
  );
}

function TemplateButton({ item }: { item: DashboardItem }) {
  const [busy, setBusy] = useState(false);

  const download = async () => {
    setBusy(true);
    try {
      const res = await dashboardFilesApi.downloadTemplate(item.id);
      const url = URL.createObjectURL(res.data as Blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = item.template_filename ?? "shablon.xlsx";
      a.click();
      URL.revokeObjectURL(url);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Button size="sm" variant="ghost" disabled={busy} onClick={download}>
      <MSIcon name="download" className="h-4 w-4 mr-1" />
      Shablon
    </Button>
  );
}

function SubmitForm({
  item,
  draft,
  onDraft,
  onApproved,
  onCancel,
}: {
  item: DashboardItem;
  draft: DashboardSubmission | null;
  onDraft: (s: DashboardSubmission) => void;
  onApproved: (s: DashboardSubmission) => void;
  onCancel: () => void;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState(draft?.title ?? "");
  const [promptText, setPromptText] = useState(item.prompt_text);
  const [userPrompt, setUserPrompt] = useState(draft?.user_prompt ?? "");
  const [file, setFile] = useState<File | null>(null);
  const [summary, setSummary] = useState(draft?.summary_text ?? "");
  const [err, setErr] = useState<string | null>(null);

  const analyse = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("file", file!);
      fd.append("title", title.trim());
      fd.append("prompt_text", promptText.trim());
      if (userPrompt.trim()) fd.append("user_prompt", userPrompt.trim());
      return dashboardFilesApi
        .analyse(item.id, fd)
        .then((r) => r.data as DashboardSubmission);
    },
    onSuccess: (s) => {
      setErr(s.ai_error ?? null);
      setSummary(s.summary_text ?? "");
      onDraft(s);
    },
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  const save = useMutation({
    mutationFn: () =>
      dashboardFilesApi
        .updateSummary(draft!.id, { summary_text: summary.trim() })
        .then((r) => r.data as DashboardSubmission),
    onSuccess: (s) => onDraft(s),
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  const approve = useMutation({
    // Save first: approving freezes the text, so an unsaved edit would be lost.
    mutationFn: async () => {
      if (summary.trim() !== (draft?.summary_text ?? "").trim()) {
        await dashboardFilesApi.updateSummary(draft!.id, {
          summary_text: summary.trim(),
        });
      }
      const res = await dashboardFilesApi.approve(draft!.id);
      return res.data as DashboardSubmission;
    },
    onSuccess: (s) => onApproved(s),
    onError: (e: unknown) => setErr(errorDetail(e)),
  });

  return (
    <div className="space-y-3 border-t pt-3">
      <div className="space-y-1.5">
        <Label htmlFor={`base-p-${item.id}`}>
          Topshiriq ko&apos;rsatmasi (prompt)
        </Label>
        <Textarea
          id={`base-p-${item.id}`}
          rows={6}
          value={promptText}
          onChange={(e) => setPromptText(e.target.value)}
          placeholder="Dashboard qanday tuzilishini yozing"
        />
        <p className="text-[11px] text-muted-foreground">
          O&apos;zgartirilgan ko&apos;rsatma ushbu va keyingi yuklashlarda ishlatiladi.
        </p>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor={`t-${item.id}`}>Sarlavha</Label>
        <Input
          id={`t-${item.id}`}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Masalan: 2026-yil avgust savdo natijalari"
        />
      </div>

      <div className="space-y-1.5">
        <Label htmlFor={`f-${item.id}`}>Excel fayl</Label>
        <Input
          id={`f-${item.id}`}
          ref={fileRef}
          type="file"
          accept=".xlsx,.xls"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
      </div>

      <div className="space-y-1.5">
        <Label htmlFor={`p-${item.id}`}>Qo&apos;shimcha ko&apos;rsatma (ixtiyoriy)</Label>
        <Textarea
          id={`p-${item.id}`}
          rows={2}
          value={userPrompt}
          onChange={(e) => setUserPrompt(e.target.value)}
          placeholder="AI e'tibor berishi kerak bo'lgan narsa"
        />
      </div>

      <div className="flex gap-2 flex-wrap">
        <Button
          size="sm"
          disabled={
            !file || !title.trim() || !promptText.trim() || analyse.isPending
          }
          onClick={() => analyse.mutate()}
        >
          <MSIcon name="auto_awesome" className="h-4 w-4 mr-1" />
          {analyse.isPending ? "Tahlil qilinmoqda..." : "Tahlil qilish"}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          disabled={analyse.isPending}
          onClick={onCancel}
        >
          Bekor qilish
        </Button>
      </div>
      {analyse.isPending && (
        <p className="text-[11px] text-muted-foreground">
          AI javobi bir necha o&apos;n soniya olishi mumkin — sahifani yopmang
        </p>
      )}

      {err && <p className="text-xs text-destructive">{err}</p>}

      {/* Tasdiqlashdan oldin xodim dashboardni ko'radi VA tahrirlaydi —
          admin uchun ishlaydigan tahrirlagichning aynan o'zi. Saqlangan
          ko'rinish topshiriqqa ham yoziladi, ya'ni keyingi fayl ham shunday
          chiqadi. */}
      {draft && (
        <div className="space-y-2 border-t pt-3">
          <Label>Dashboard ko&apos;rinishi</Label>
          <SubmissionDashboardEditor
            submissionId={draft.id}
            dashboard={draft.dashboard}
            spec={draft.dashboard_spec}
            onSaved={(patch) => onDraft({ ...draft, ...patch })}
          />
        </div>
      )}

      {draft && (
        <div className="space-y-2 border-t pt-3">
          <Label htmlFor={`s-${item.id}`}>AI xulosasi — tahrirlash mumkin</Label>
          <Textarea
            id={`s-${item.id}`}
            rows={10}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
          />
          <div className="flex gap-2 flex-wrap">
            <Button
              size="sm"
              variant="outline"
              disabled={!summary.trim() || save.isPending}
              onClick={() => save.mutate()}
            >
              {save.isPending ? "Saqlanmoqda..." : "Saqlash"}
            </Button>
            <Button
              size="sm"
              disabled={!summary.trim() || approve.isPending}
              onClick={() => approve.mutate()}
            >
              <MSIcon name="check" className="h-4 w-4 mr-1" />
              {approve.isPending ? "Tasdiqlanmoqda..." : "Tasdiqlash"}
            </Button>
          </div>
          <p className="text-[11px] text-muted-foreground">
            Tasdiqlangandan keyin xulosa dashboardda ko&apos;rinadi va tahrirlanmaydi
          </p>
        </div>
      )}
    </div>
  );
}
