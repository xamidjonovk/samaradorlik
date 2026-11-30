"use client";

/**
 * Step one: the admin certifies that the grid was read correctly.
 *
 * No prompt, no dashboard building — that is the employee's job. All this
 * screen asks is "does what you see below match the file you uploaded?".
 *
 * It exists because every range the employee later drags is anchored to a
 * coordinate. If the parser misread the sheet — a shifted header, a sheet
 * that came through empty — the addresses are wrong from the start, and
 * nothing downstream would look wrong: the dashboard would render completely,
 * reading the wrong cells.
 */
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { MSIcon } from "@/components/ui/ms-icon";
import type { GridWorkbook } from "@/shared/types/grid";
import { SheetGrid } from "./SheetGrid";

type Props = {
  workbook: GridWorkbook;
  confirmedAt?: string | null;
  onConfirm: () => Promise<void> | void;
};

export function TemplateConfirm({ workbook, confirmedAt, onConfirm }: Props) {
  const [sheetName, setSheetName] = useState(workbook.sheet_names[0] ?? "");
  const [busy, setBusy] = useState(false);

  const emptySheets = (workbook.sheets ?? []).filter((s) => !s.error && s.rows === 0);

  return (
    <div className="space-y-3">
      <div className="rounded-[12px] border p-3">
        <div className="text-sm font-medium">Shablonni tekshiring</div>
        <p className="mt-1 text-xs text-muted-foreground">
          Quyidagi jadval Excel faylingizdagi bilan bir xilmi? Tasdiqlangandan
          keyin topshiriq xodimga yuboriladi va u shu kataklardan dashboard
          yig&apos;adi.
        </p>
      </div>

      {/* A sheet that parsed to nothing must SAY so. An empty grid looks
          deliberate, and the admin would confirm a file nobody could use. */}
      {emptySheets.length > 0 && (
        <div className="rounded-[8px] bg-destructive/10 px-3 py-2 text-xs text-destructive">
          Bo&apos;sh o&apos;qilgan varaq: {emptySheets.map((s) => s.name).join(", ")}.
          Fayl to&apos;g&apos;ri ekanini tekshiring.
        </div>
      )}
      {workbook.note && (
        <div className="rounded-[8px] bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          {workbook.note}
        </div>
      )}

      <SheetGrid workbook={workbook} sheetName={sheetName} onSheetChange={setSheetName} />

      <div className="flex items-center gap-2">
        {confirmedAt ? (
          <div className="flex items-center gap-1.5 text-xs text-emerald-600 dark:text-emerald-400">
            <MSIcon name="check_circle" className="h-4 w-4" />
            Tasdiqlangan
          </div>
        ) : (
          <Button type="button" disabled={busy}
            onClick={async () => { setBusy(true); try { await onConfirm(); } finally { setBusy(false); } }}>
            <MSIcon name="check" className="mr-1 h-4 w-4" />
            {busy ? "Tasdiqlanmoqda…" : "Jadval mos — tasdiqlash"}
          </Button>
        )}
      </div>
    </div>
  );
}

export default TemplateConfirm;
