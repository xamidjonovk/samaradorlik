"use client";

/**
 * What will actually be published, shown before the employee approves it.
 *
 * Approval freezes the submission, so until now the only way to see the result
 * was to make it permanent. This renders the SAME component the dashboard page
 * uses, against the same data, so there is nothing left to discover afterwards.
 *
 * Two things it refuses to be quiet about, because both look identical to a
 * dashboard that is merely still loading:
 *
 * - an EMPTY dashboard. Nothing was built, or every block was dropped as
 *   unreadable. A blank dialog reads as "not ready yet"; it is actually "this
 *   is what everyone will see".
 * - UNSAVED editor changes. `dashboard` is the last SAVED computation, and
 *   approving publishes exactly that. Previewing the saved layout while the
 *   builder shows a newer one — and then approving — would drop work with no
 *   symptom at all.
 */
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog";
import { MSIcon } from "@/components/ui/ms-icon";
import ReportDashboard, { isDashboardEmpty } from "@/components/reports/ReportDashboard";
import type { ReportDashboardData } from "@hokimiyat/shared/types";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  dashboard?: ReportDashboardData | null;
  summary: string;
  /** True while the builder holds edits that have not been saved. */
  dirty: boolean;
  onApprove: () => void;
  approving: boolean;
};

export function SubmissionPreview({
  open, onOpenChange, title, dashboard, summary, dirty, onApprove, approving,
}: Props) {
  const empty = isDashboardEmpty(dashboard);

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-[96vw] sm:max-w-[92vw] lg:max-w-5xl h-[92vh] grid-rows-[auto_minmax(0,1fr)_auto] overflow-hidden">
        <DialogHeader>
          <DialogTitle>{title || "Hisobot"}</DialogTitle>
          <DialogDescription>
            Tasdiqlangandan keyin dashboard aynan shunday ko&apos;rinadi va
            o&apos;zgartirib bo&apos;lmaydi
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3 overflow-y-auto pr-1">
          {dirty && (
            <div className="rounded-[8px] bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
              Konstruktorda saqlanmagan o&apos;zgarishlar bor. Quyida oxirgi
              SAQLANGAN ko&apos;rinish turibdi va tasdiqlansa aynan shu chop
              etiladi — avval «Saqlash» ni bosing.
            </div>
          )}

          {empty ? (
            <div className="rounded-[12px] border border-dashed p-6 text-center text-sm text-muted-foreground">
              Dashboard bo&apos;sh. Konstruktorda element qo&apos;shing va
              «Saqlash» ni bosing — hozir tasdiqlansa, dashboardda hech narsa
              ko&apos;rinmaydi.
            </div>
          ) : (
            <ReportDashboard data={dashboard} />
          )}

          {summary.trim() && (
            <div className="rounded-[12px] border p-3">
              <div className="mb-1 text-[11px] font-medium text-muted-foreground">
                Xulosa matni
              </div>
              <p className="whitespace-pre-wrap text-sm">{summary}</p>
            </div>
          )}
        </div>

        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            Yopish
          </Button>
          <Button disabled={approving} onClick={onApprove}>
            <MSIcon name="check" className="mr-1 h-4 w-4" />
            {approving ? "Tasdiqlanmoqda..." : "Tasdiqlash"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default SubmissionPreview;
