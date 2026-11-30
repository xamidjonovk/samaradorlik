"use client";

/**
 * Edit a submission's dashboard.
 *
 * A thin wrapper now. It used to host DashboardSpecEditor — 2953 lines of
 * sheet pickers, column selects, aggregate dropdowns and prompt boxes — and
 * all of that is replaced by picking cells out of the sheet itself.
 *
 * What it still owns: loading the grid for this submission, holding the spec
 * while it is edited, and saving. The spec is written to the submission AND
 * to the item, which is what makes the layout survive into next period.
 */
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { MSIcon } from "@/components/ui/ms-icon";
import { DashboardBuilder } from "@/components/builder/DashboardBuilder";
import { DriftWarning, type DriftInfo } from "@/components/builder/DriftWarning";
import { dashboardFilesApi } from "@hokimiyat/shared/api";
import { EMPTY_SPEC, type CellSpec, type GridWorkbook } from "@/shared/types/grid";

type Props = {
  submissionId: string;
  itemId: string;
  initialSpec?: CellSpec | null;
  drift?: DriftInfo | null;
  onSaved?: (dashboard: unknown) => void;
  /**
   * Ixtiyoriy IKKINCHI tugma: ta'rif saqlangandan KEYIN bajariladigan amal
   * («Dashboardga chiqarish» — saqlab, so'ng tasdiqlaydi).
   *
   * Nega bu yerda, tashqarida emas: tasdiqlash SAQLANGAN hisobni chop etadi,
   * shuning uchun saqlash bilan orasiga hech narsa tushmasligi kerak. Tashqi
   * tugma avval «saqla» deb, keyin alohida «tasdiqla» deganida ekrandagi
   * saqlanmagan o'zgarish jimgina tushib qolardi.
   */
  primaryAction?: {
    label: string;
    pendingLabel: string;
    icon?: string;
    run: () => Promise<void> | void;
  };
  /**
   * Whether the spec on screen differs from the one last saved. Approving
   * publishes the SAVED computation, so a caller that offers an approve button
   * has to be able to say that the two are not the same.
   */
  onDirtyChange?: (dirty: boolean) => void;
};

export function SubmissionDashboardEditor({
  submissionId, itemId, initialSpec, drift, onSaved, onDirtyChange, primaryAction,
}: Props) {
  const [workbook, setWorkbook] = useState<GridWorkbook | null>(null);
  const [spec, setSpec] = useState<CellSpec>(initialSpec ?? EMPTY_SPEC);
  const [savedSpec, setSavedSpec] = useState(() =>
    JSON.stringify(initialSpec ?? EMPTY_SPEC));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const dirty = JSON.stringify(spec) !== savedSpec;
  useEffect(() => { onDirtyChange?.(dirty); }, [dirty, onDirtyChange]);

  useEffect(() => {
    let cancelled = false;
    dashboardFilesApi
      .grid(itemId)
      .then((r) => { if (!cancelled) setWorkbook(r.data as GridWorkbook); })
      .catch((e) => {
        if (!cancelled) {
          setError((e as { response?: { data?: { detail?: string } } })?.response?.data?.detail
            ?? "Faylni o'qib bo'lmadi");
        }
      });
    return () => { cancelled = true; };
  }, [itemId]);

  const save = async (after?: () => Promise<void> | void) => {
    setBusy(true);
    setError(null);
    try {
      const res = await dashboardFilesApi.updateSubmissionDashboard(submissionId, {
        spec, save_to_item: true,
      });
      const data = res.data as { dashboard?: unknown; ai_error?: string | null };
      // Blocks the definition could not resolve. A block that silently
      // vanished looks like a figure nobody added.
      if (data.ai_error) setError(data.ai_error);
      // The server returns the CLEANED spec: blocks it refused are gone from
      // it. Marking the on-screen spec as saved would then claim the two match
      // when they do not, so what was sent is what counts as saved.
      setSavedSpec(JSON.stringify(spec));
      onSaved?.(data.dashboard);
      // Saqlash muvaffaqiyatli bo'lgandagina — aks holda tasdiqlash eski
      // ta'rifni chop etib yuborardi.
      if (after) await after();
    } catch (e) {
      setError((e as { response?: { data?: { detail?: string } } })?.response?.data?.detail
        ?? "Saqlab bo'lmadi");
    } finally {
      setBusy(false);
    }
  };

  if (error && !workbook) {
    return <div className="rounded-[12px] bg-destructive/10 p-3 text-sm text-destructive">{error}</div>;
  }
  if (!workbook) {
    return <div className="p-6 text-center text-sm text-muted-foreground">Yuklanmoqda…</div>;
  }

  return (
    <div className="space-y-3">
      {drift?.drifted && <DriftWarning drift={drift} onReview={() => { /* the grid is already below */ }} />}
      {error && (
        <div className="rounded-[8px] bg-amber-50 px-3 py-2 text-xs text-amber-900 whitespace-pre-line dark:bg-amber-950/40 dark:text-amber-200">
          {error}
        </div>
      )}
      <DashboardBuilder workbook={workbook} spec={spec} onChange={setSpec} />
      <div className="flex items-center justify-end gap-2">
        {dirty && (
          <span className="text-[11px] text-amber-600 dark:text-amber-400">
            Saqlanmagan o&apos;zgarishlar bor
          </span>
        )}
        <Button
          type="button"
          variant={primaryAction ? "outline" : "default"}
          onClick={() => save()}
          disabled={busy}
        >
          <MSIcon name="save" className="mr-1 h-4 w-4" />
          {busy ? "Saqlanmoqda…" : "Saqlash"}
        </Button>
        {primaryAction && (
          <Button
            type="button"
            onClick={() => save(primaryAction.run)}
            disabled={busy}
          >
            <MSIcon name={primaryAction.icon ?? "rocket_launch"} className="mr-1 h-4 w-4" />
            {busy ? primaryAction.pendingLabel : primaryAction.label}
          </Button>
        )}
      </div>
    </div>
  );
}

export default SubmissionDashboardEditor;
