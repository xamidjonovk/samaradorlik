"use client";

/**
 * Yuklangan hisobot dashboardini xodimning o'zi tahrirlashi.
 *
 * Admin topshiriq yaratishda ko'rinishni sozlaydi, lekin xodimning jadvali
 * har safar bir xil bo'lmaydi: ustun qo'shilishi, nomlar o'zgarishi, ortiqcha
 * diagramma kerak bo'lmasligi mumkin. Shuning uchun bu yerda AYNAN admin
 * ishlatadigan tahrirlagich turadi — farqi shundaki, hisoblash serverdagi
 * saqlangan fayl bo'yicha ketadi (`PATCH /submissions/{id}/dashboard`), ya'ni
 * faylni qayta yuklash shart emas.
 *
 * «Saqlash» tugmasi ko'rinishni topshiriqqa ham yozadi: keyingi safar xodim
 * hech narsa sozlamasdan yangi fayl yuklasa, dashboard shu tarkibda chiqadi.
 */

import { useCallback, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { dashboardFilesApi } from "@hokimiyat/shared/api";
import type {
  DashboardSubmission,
  ReportDashboardData,
  ReportDashboardSpec,
  ReportSheet,
} from "@hokimiyat/shared/types";

import DashboardSpecEditor, {
  EMPTY_SPEC,
  type SpecPreview,
} from "@/components/reports/DashboardSpecEditor";

export default function SubmissionDashboardEditor({
  submissionId,
  dashboard,
  spec,
  onSaved,
}: {
  submissionId: string;
  dashboard?: ReportDashboardData | null;
  spec?: ReportDashboardSpec | null;
  /** Saqlangandan keyin ota-komponentdagi qoralamaga qo'shiladigan
   *  o'zgarishlar. To'liq obyekt EMAS — aks holda `id`, `status` va xulosa
   *  matni yo'qolib, tasdiqlash tugmasi ishlamay qolardi. */
  onSaved?: (patch: Partial<DashboardSubmission>) => void;
}) {
  const [draftSpec, setDraftSpec] = useState<ReportDashboardSpec | null>(
    spec ?? EMPTY_SPEC,
  );
  const [savedAt, setSavedAt] = useState<string | null>(null);

  // Varaqlar/ustunlar ro'yxati — «Element qo'shish» tugmalari shusiz o'chiq
  // turadi. Saqlangan fayl serverda qayta o'qiladi, shuning uchun bu so'rov
  // hisoblashdan alohida va tahrirlagich ochilishi bilan ketadi.
  const { data: availableSheets } = useQuery({
    queryKey: ["submission-sheets", submissionId],
    queryFn: () =>
      dashboardFilesApi
        .submissionSheets(submissionId)
        .then((r) => r.data as ReportSheet[]),
    staleTime: 5 * 60_000,
  });

  // Birinchi renderda dashboard darhol ko'rinsin — u yuklashda allaqachon
  // hisoblangan, qayta so'rash shart emas.
  const initialPreview = useMemo<SpecPreview | null>(
    () =>
      dashboard
        ? { spec: spec ?? EMPTY_SPEC, dashboard, sheets: [], ai_error: null }
        : null,
    [dashboard, spec],
  );

  const apply = useCallback(
    async (next: ReportDashboardSpec, aiPrompt?: string): Promise<SpecPreview> => {
      const res = await dashboardFilesApi.updateSubmissionDashboard(
        submissionId,
        next,
        true,
        aiPrompt,
      );
      const data = res.data as SpecPreview;
      setSavedAt(new Date().toLocaleTimeString("uz-UZ", { hour: "2-digit", minute: "2-digit" }));
      onSaved?.({ dashboard: data.dashboard, dashboard_spec: data.spec });
      return data;
    },
    [submissionId, onSaved],
  );

  const recompute = useCallback(
    (next: ReportDashboardSpec) => apply(next),
    [apply],
  );

  // Qo'shimcha ko'rsatma AI'ga boradi va natija AYNAN shu yo'l bilan
  // saqlanadi — «so'radim, chiqdi, lekin saqlanmadi» holati bo'lmasin.
  const askAi = useCallback(
    (next: ReportDashboardSpec, prompt: string) => apply(next, prompt),
    [apply],
  );

  return (
    <div className="space-y-2">
      <DashboardSpecEditor
        file={null}
        promptText=""
        title=""
        spec={draftSpec}
        onSpecChange={setDraftSpec}
        recompute={recompute}
        askAi={askAi}
        availableSheets={availableSheets}
        initialPreview={initialPreview}
        recomputeLabel="Saqlash va qayta hisoblash"
        autoApply
      />
      <p className="text-[11px] text-muted-foreground">
        {savedAt
          ? `Saqlandi (${savedAt}). Keyingi safar yangi fayl yuklaganingizda dashboard shu ko'rinishda chiqadi.`
          : "Blok qo'shish/o'chirish darhol saqlanadi. Nom yoki ustunni o'zgartirsangiz — «Saqlash va qayta hisoblash» tugmasini bosing."}
      </p>
    </div>
  );
}
