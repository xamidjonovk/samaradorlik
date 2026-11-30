"use client";

/**
 * The file changed shape under a saved layout.
 *
 * The wording carries the whole weight here, because the failure being
 * prevented is invisible: a dashboard that renders completely and correctly
 * while quietly leaving out whatever rows were added. There is no error, no
 * gap on screen, nothing to notice. So this says it in plain Uzbek rather
 * than showing a generic "something changed" banner.
 */
import { Button } from "@/components/ui/button";
import { MSIcon } from "@/components/ui/ms-icon";

export interface DriftInfo {
  drifted: boolean;
  sheets: Record<string, [number, number]>;
  affected: { sheet: string; ref: string; rows: number }[];
  message: string;
}

type Props = {
  drift: DriftInfo;
  onReview: () => void;
};

export function DriftWarning({ drift, onReview }: Props) {
  if (!drift?.drifted) return null;

  return (
    <div className="rounded-[12px] border border-amber-400/60 bg-amber-50 p-3 dark:bg-amber-950/30">
      <div className="flex items-start gap-2">
        <MSIcon name="warning" className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
        <div className="min-w-0 flex-1 space-y-2">
          <div className="text-sm font-medium text-amber-900 dark:text-amber-200">
            Fayl tuzilishi o&apos;zgargan
          </div>

          <div className="space-y-0.5 text-xs text-amber-900/90 dark:text-amber-200/90">
            {Object.entries(drift.sheets).map(([sheet, [was, now]]) => (
              <div key={sheet}>
                «{sheet}»: {was} qator edi, endi {now}
              </div>
            ))}
          </div>

          <p className="text-xs text-amber-900/90 dark:text-amber-200/90">
            Saqlangan dashboard eski kataklarga qarab turibdi. Dashboard
            to&apos;liq ko&apos;rinadi, lekin yangi qatorlar hisobga
            olinmasligi mumkin — ya&apos;ni raqamlar to&apos;g&apos;ridek
            ko&apos;rinib, aslida kam bo&apos;lishi mumkin.
          </p>

          {drift.affected.length > 0 && (
            <div className="text-xs text-amber-900/80 dark:text-amber-200/80">
              Tekshirish kerak:{" "}
              {drift.affected.map((a) => `${a.sheet}!${a.ref}`).join(", ")}
            </div>
          )}

          <Button type="button" size="sm" className="h-7 px-3 text-xs" onClick={onReview}>
            Oraliqlarni tekshirish
          </Button>
        </div>
      </div>
    </div>
  );
}

export default DriftWarning;
