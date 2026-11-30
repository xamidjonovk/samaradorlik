"use client";

import { useSearchParams } from "next/navigation";
import { ProblemCreatePageForm } from "@/components/problems/ProblemCreatePageForm";

import { Card, CardContent } from "@/components/ui/card";
import { MSIcon } from "@/components/ui/ms-icon";

export default function NewProblemPage() {
  const params = useSearchParams();
  return (
    <main className="mx-auto w-full max-w-3xl px-4 py-5 sm:px-6">
      <Card className="mb-5 border-border bg-card">
        <CardContent className="space-y-3 p-4 sm:p-5">
          <div className="flex items-start gap-3">
            <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-primary/15 text-primary">
              <MSIcon name="psychology" className="h-5 w-5" />
            </span>
            <div className="min-w-0">
              <p className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">
                AI bilan ildiz sabab tahlili
              </p>
              <h1 className="mt-1 text-2xl font-bold">Muammoli vaziyatni qayd etish</h1>
              <p className="mt-1.5 text-sm text-muted-foreground">
                Fakt va dalillarni kiriting. AI 3–5 ta “Nega?” savoli bilan ildiz sababni aniqlaydi, to‘g‘ri rahbar qarori uchun.
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      <ProblemCreatePageForm
        taskId={params.get("task_id") ?? undefined}
        responseId={params.get("response_id") ?? undefined}
      />
    </main>
  );
}
