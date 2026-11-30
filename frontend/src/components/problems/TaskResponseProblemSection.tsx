"use client";

import Link from "next/link";
import { Button } from "@/components/ui/button";
import { MSIcon } from "@/components/ui/ms-icon";

/** Embeddable hook-up for the task response form. It intentionally creates a
 * durable problem draft first; the task response owner can pass its eventual
 * response id when it has one, without coupling domains in the browser. */
export function TaskResponseProblemSection({ taskId, responseId }: { taskId: string; responseId?: string }) {
  const query = new URLSearchParams({ task_id: taskId, ...(responseId ? { response_id: responseId } : {}) });
  return (
    <div className="rounded-xl border border-border bg-card p-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
            <p className="text-sm font-semibold text-foreground">Ijro bilan bog‘liq muammoli vaziyat bormi?</p>
          <p className="mt-1 text-xs text-muted-foreground">
            Topshiriqni to‘xtatmasdan, alohida muammo holati ochib AI bilan ildiz sababni aniqlang.
          </p>
        </div>
        <Button asChild size="sm" variant="outline">
          <Link href={`/problems/new?${query.toString()}`}>
            <MSIcon name="add_alert" className="mr-1 h-4 w-4" />
            Muammo qo‘shish
          </Link>
        </Button>
      </div>
    </div>
  );
}
