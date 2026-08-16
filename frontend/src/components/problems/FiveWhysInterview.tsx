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
    <div className="space-y-2 border-t border-border p-3">
      <div className="rounded-2xl border border-border bg-muted/35 p-2">
        <Textarea
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
          placeholder="Javobingizni oddiy tilda yozing…"
          rows={3}
          className="resize-none border-0 bg-transparent text-foreground shadow-none"
        />
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border/50 pt-2">
          <button type="button" className="text-xs text-primary hover:underline" onClick={() => setAnswer("Boshqa ma’lumot yo‘q, bori shu. Mavjud ma’lumotlar asosida xulosa qiling.")}>Boshqa ma’lumot yo‘q — bori shu</button>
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
      {error ? <p role="alert" className="text-xs text-destructive">{error}</p> : null}
    </div>
  );
}

export function FiveWhysChat({ problem }: { problem: ProblemCase }) {
  const steps = problem.why_steps ?? [];
  const active = steps.find((step) => !step.answer);

  return (
    <section className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
      <header className="flex items-center gap-3 border-b border-border bg-muted/45 px-4 py-3">
        <span className="flex h-9 w-9 items-center justify-center rounded-full bg-primary text-primary-foreground"><MSIcon name="psychology" className="h-5 w-5"/></span>
        <div><h2 className="font-semibold text-foreground">5 Whys tahlil guruhi</h2><p className="text-xs text-muted-foreground">AI tahlilchi bilan oddiy chat ko‘rinishida javob bering</p></div>
      </header>
      <div className="max-h-[55dvh] min-h-56 space-y-3 overflow-y-auto bg-muted/20 p-4">
        {steps.length ? steps.map((step) => (
          <div key={step.id} className="space-y-2">
            <article className="flex items-end gap-2">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-bold text-primary-foreground">AI</span>
              <div className="max-w-[85%] rounded-2xl rounded-bl-sm border border-border bg-card px-3 py-2 shadow-sm">
                <p className="text-xs font-semibold text-primary">Tahlilchi agent · {step.level}-savol</p>
                <p className="mt-1 text-sm leading-6 text-foreground">{step.question}</p>
              </div>
            </article>
            {step.answer ? <article className="flex justify-end"><div className="max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-3 py-2 text-primary-foreground shadow-sm"><p className="text-xs font-semibold text-primary-foreground/70">Siz</p><p className="mt-1 whitespace-pre-wrap text-sm leading-6">{step.answer}</p></div></article> : null}
          </div>
        )) : <div className="flex min-h-48 items-center justify-center text-center text-sm text-muted-foreground">Tahlil boshlanganda agentning birinchi savoli shu yerda chiqadi.</div>}
      </div>
      {active ? <FiveWhysInterview key={active.id} problem={problem} step={active}/> : problem.root_cause ? <div className="border-t border-border bg-emerald-500/10 p-4 text-sm text-foreground"><b>Tahlil yakunlandi:</b> {problem.root_cause.text}</div> : null}
    </section>
  );
}
