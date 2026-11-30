import { FileText } from "lucide-react";

interface SummaryCardProps {
  summary: string;
}

export function SummaryCard({ summary }: SummaryCardProps) {
  return (
    /* FIX 7: summary heading (text-lg/font-semibold) was only one weight step above body (text-base)
       — insufficient hierarchy. Increased heading to text-xl/font-bold and added bottom border
       separator to visually divide label from content, giving the card gov-grade authority. */
    <section
      aria-labelledby="summary-heading"
      className="rounded-xl border border-primary-200 dark:border-primary-800 border-l-4 border-l-primary-700 bg-gradient-to-r from-primary-50 to-white dark:from-primary-950/30 dark:to-zinc-900 shadow-sm overflow-hidden"
    >
      <div className="flex items-center gap-2.5 px-6 py-4 border-b border-primary-100 dark:border-primary-900/50">
        <FileText className="h-5 w-5 text-primary-700 dark:text-primary-400 shrink-0" aria-hidden="true" />
        <h2 id="summary-heading" className="text-xl font-bold text-primary-900 dark:text-primary-200 tracking-tight">
          Qisqacha mazmun
        </h2>
      </div>
      <p className="px-6 py-5 text-base leading-relaxed text-zinc-700 dark:text-zinc-300">
        {summary}
      </p>
    </section>
  );
}
