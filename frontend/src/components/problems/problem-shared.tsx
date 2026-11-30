"use client";

import { MSIcon } from "@/components/ui/ms-icon";
import { Badge } from "@/components/ui/badge";
import type { ProblemCase, ProblemSeverity, ProblemStatus } from "@hokimiyat/shared/types";

const severity: Record<ProblemSeverity, { label: string; className: string }> = {
  low: { label: "Past", className: "border-emerald-200/70 bg-emerald-50 text-emerald-700" },
  medium: { label: "O‘rta", className: "border-amber-200 bg-amber-50 text-amber-800" },
  high: { label: "Yuqori", className: "border-orange-200 bg-orange-50 text-orange-800" },
  critical: { label: "Kritik", className: "border-red-200 bg-red-50 text-red-800" },
};

const statuses: Partial<Record<ProblemStatus, string>> = {
  draft: "Qoralama", interviewing_reporter: "AI savol bermoqda", collecting_responses: "Javoblar yig‘ilmoqda",
  analyzing: "Tahlil qilinmoqda", needs_more_info: "Ma’lumot yetarli emas", root_cause_ready: "Ildiz sabab tayyor",
  reporter_review: "Sizning tasdig‘ingiz kutilmoqda", ready_to_send: "Yuborishga tayyor",
  ready_to_send_with_pending: "Yuborishga tayyor — javoblar kutilmoqda", incomplete_escalated: "To‘liq bo‘lmagan holda yuborilgan",
  sent_to_leader: "Rahbar ko‘rib chiqmoqda", leader_reviewing: "Rahbar ko‘rib chiqmoqda", escalated_to_next_leader: "Yuqoriga yuborilgan",
  council_case_created: "AI Kengashda", actioned: "Amalga oshirilmoqda", resolved: "Hal bo‘ldi", closed: "Yopilgan",
  critical_early_alert: "Dastlabki kritik signal", paused_by_reporter: "To‘xtatilgan", awaiting_leader_selection: "Rahbar tanlanishi kutilmoqda",
  restricted_review: "Himoyalangan tekshiruv",
};

export function problemStatusLabel(status: ProblemStatus) { return statuses[status] ?? status.replaceAll("_", " "); }
export function formatProblemDate(value?: string | null) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("uz-UZ", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

export function SeverityBadge({ value }: { value: ProblemSeverity }) {
  const item = severity[value];
  return <Badge variant="outline" className={item.className}><MSIcon name={value === "critical" ? "priority_high" : "flag"} className="mr-1 h-3.5 w-3.5" />{item.label}</Badge>;
}

export function ProblemStatusBadge({ value }: { value: ProblemStatus }) {
  const className =
    value === "resolved" || value === "closed"
      ? "border-emerald-200 bg-emerald-50 text-emerald-700"
      : value === "critical_early_alert" || value === "needs_more_info"
        ? "border-amber-200 bg-amber-50 text-amber-800"
        : value === "sent_to_leader" || value === "leader_reviewing" || value === "council_case_created"
          ? "border-primary/20 bg-primary/5 text-primary"
          : "border-border bg-muted text-muted-foreground";

  return (
    <Badge variant="outline" className={className}>
      <span className="mr-1.5 h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
      {problemStatusLabel(value)}
    </Badge>
  );
}

export function ProblemCard({ problem, onOpen }: { problem: ProblemCase; onOpen: () => void }) {
  return (
    <button
      type="button"
      onClick={onOpen}
      className="group relative w-full overflow-hidden rounded-2xl border border-border bg-card p-4 text-left shadow-sm transition duration-200 hover:-translate-y-0.5 hover:border-primary/30 hover:shadow-md focus-visible:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/40 sm:p-5"
    >
      <div className="pointer-events-none absolute right-0 top-0 h-24 w-24 translate-x-5 -translate-y-8 rounded-full bg-primary/10 blur-2xl" />
      <div className="pointer-events-none absolute left-0 top-1/2 h-16 w-16 -translate-x-8 -translate-y-2 rounded-full bg-violet-400/10 blur-2xl" />
      <div className="relative flex items-start gap-3.5">
        <div
          className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-xl ring-1 ring-inset ring-black/5 ${
            problem.severity === "critical"
              ? "bg-red-100 text-red-700"
              : problem.severity === "high"
                ? "bg-orange-100 text-orange-700"
                : "bg-primary/10 text-primary"
          }`}
        >
          <MSIcon name="report_problem" className="h-5 w-5" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-3">
            <p className="min-w-0 flex-1 font-semibold leading-5 text-foreground">
              {problem.title}
            </p>
            <div className="shrink-0">
              <SeverityBadge value={problem.severity} />
            </div>
          </div>
          <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">
            {problem.executive_summary || problem.description}
          </p>
        </div>
      </div>

      <div className="relative mt-4 flex flex-wrap items-center gap-2 border-t border-border/70 pt-3">
        <ProblemStatusBadge value={problem.status} />
        <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
          <MSIcon name="schedule" className="h-3.5 w-3.5" />
          Yangilangan: {formatProblemDate(problem.updated_at || problem.created_at)}
        </span>
        <span className="ml-auto hidden items-center gap-1 text-xs font-medium text-primary sm:inline-flex">
          Tafsilotlar
          <MSIcon name="arrow_forward" className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
        </span>
        {problem.pending_requests?.length ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-1 text-xs font-medium text-amber-800">
            <MSIcon name="hourglass_top" className="h-3.5 w-3.5" />
            {problem.pending_requests.length} javob kutilmoqda
          </span>
        ) : null}
        {problem.why_steps?.length ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-muted px-2 py-1 text-xs text-muted-foreground">
            <MSIcon name="account_tree" className="h-3.5 w-3.5" />
            {problem.why_steps.length} ta savol
          </span>
        ) : null}
        <span className="ml-auto inline-flex items-center text-primary sm:hidden" aria-hidden="true">
          <MSIcon name="arrow_forward" className="h-4 w-4" />
        </span>
      </div>
    </button>
  );
}
