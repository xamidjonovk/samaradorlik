"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { problemsApi } from "@hokimiyat/shared/api";
import type { ProblemCase, ProblemWhyStep } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { MSIcon } from "@/components/ui/ms-icon";

/**
 * AI savol-javob moduli: har bir bosqichni alohida, aniq va vizual ko‘rinishda
 * ko‘rsatadi. Xulosa berilmaydi — faqat foydalanuvchi javobi saqlanadi.
 */
export function FiveWhysInterview({ problem, step }: { problem: ProblemCase; step: ProblemWhyStep }) {
  const qc = useQueryClient();
  const [answer, setAnswer] = useState(step.answer ?? "");
  const [error, setError] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: () =>
      problemsApi.answerWhy(problem.id, step.id, {
        text: answer.trim(),
        expected_version: problem.version ?? 0,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["problem", problem.id] }),
    onError: () =>
      setError("Javobni saqlab bo‘lmadi. Holat yangilangan bo‘lishi mumkin; sahifani yangilang."),
  });

  return (
    <section className="rounded-2xl border border-border bg-card p-4">
      <div className="flex gap-3">
        <span
          className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary/15 text-sm font-bold text-primary"
          aria-label={`Savol bosqichi ${step.level}`}
        >
          {step.level}
        </span>
        <div>
          <p className="text-sm font-semibold text-foreground">AI savol paneli</p>
          <p className="mt-1 text-sm leading-7 text-foreground">{step.question}</p>
          {step.question_goal ? (
            <p className="mt-1 text-xs text-muted-foreground">Savol maqsadi: {step.question_goal}</p>
          ) : null}
        </div>
      </div>

      <div className="mt-4 space-y-2">
        <Textarea
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
          placeholder="Tasdiqlangan faktlar, sana va dalillarni yozing…"
          rows={4}
          className="bg-muted text-foreground"
        />
        {error ? <p role="alert" className="text-xs text-destructive">{error}</p> : null}
        <div className="flex justify-end">
          <Button
            size="sm"
            loading={save.isPending}
            disabled={!answer.trim()}
            onClick={() => save.mutate()}
          >
            <MSIcon name="check" className="mr-1 h-4 w-4" />
            Javobni saqlash
          </Button>
        </div>
      </div>
    </section>
  );
}
