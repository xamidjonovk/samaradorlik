"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { problemsApi } from "@hokimiyat/shared/api";
import type { ProblemCase, ProblemInformationRequestSuggestion } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { MSIcon } from "@/components/ui/ms-icon";
import { useAuthStore } from "@/store/authStore";

const detail = (e: unknown) => (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? "So‘rov yuborilmadi.";
function portrait(person: ProblemInformationRequestSuggestion["recipient"]) { return person.avatar_url ? <img src={person.avatar_url} alt="" className="h-9 w-9 rounded-full object-cover" /> : <span className="flex h-9 w-9 items-center justify-center rounded-full bg-primary/10 text-sm font-bold text-primary">{person.full_name.slice(0, 1)}</span>; }

/** AI only proposes a precise, auditable recipient. Reporter controls the
 * final wording, deadline, and the single explicit send. */
export function InformationRequestSuggestions({ problemId }: { problemId: string }) {
  const qc = useQueryClient();
  const me = useAuthStore((state) => state.user);
  const problem = qc.getQueryData<ProblemCase>(["problem", problemId]);
  const canSuggest = !!me && problem?.reporter.id === me.id;

  const [selected, setSelected] = useState<ProblemInformationRequestSuggestion | null>(null);
  const [question, setQuestion] = useState("");
  const [dueAt, setDueAt] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const suggestions = useQuery({
    queryKey: ["problem-request-suggestions", problemId],
    queryFn: () =>
      problemsApi
        .informationRequestSuggestions(problemId)
        .then((r) => r.data as ProblemInformationRequestSuggestion[]),
    enabled: canSuggest,
  });

  const create = useMutation({
    mutationFn: () =>
      problemsApi.createInformationRequest(problemId, {
        recipient_id: selected!.recipient.id,
        question_text: question.trim(),
        selection_basis: selected!.selection_basis,
        expected_version: problem!.version!,
        due_at: dueAt ? new Date(dueAt).toISOString() : undefined,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["problem", problemId] });
      qc.invalidateQueries({ queryKey: ["problem-request-suggestions", problemId] });
      setSelected(null);
      setQuestion("");
      setDueAt("");
    },
    onError: (e) => setErr(detail(e)),
  });

  if (!canSuggest) return null;

  return (
    <section className="rounded-2xl border border-border bg-card p-4">
      <div className="flex items-start gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
          <MSIcon name="person_search" className="h-5 w-5" />
        </span>
        <div>
          <h2 className="font-semibold">Mas’uldan ma’lumot so‘rash</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            AI faqat tizimdagi aniq bog‘liqlikka qarab nomzod taklif qiladi. Yuborish faqat siz tasdiqlasangiz, bitta xodimga yuboriladi.
          </p>
        </div>
      </div>

      {suggestions.isLoading ? (
        <p className="mt-4 text-sm text-muted-foreground">Mos mas’ullar aniqlanmoqda…</p>
      ) : suggestions.isError ? (
        <p role="alert" className="mt-4 text-sm text-destructive">
          Takliflarni yuklab bo‘lmadi. Keyinroq qayta urinib ko‘ring.
        </p>
      ) : suggestions.data?.length ? (
        <div className="mt-4 space-y-2">
          {suggestions.data.map((item) => (
            <article
              key={item.recipient.id}
              className={`rounded-xl border p-3 ${
                selected?.recipient.id === item.recipient.id
                  ? "border-primary bg-primary/5"
                  : "border-border"
              }`}
            >
              <div className="flex gap-3">
                {portrait(item.recipient)}
                <div className="min-w-0 flex-1">
                  <p className="font-medium text-foreground">{item.recipient.full_name}</p>
                  <p className="text-xs text-muted-foreground">
                    {[item.recipient.job_title, item.recipient.department_name]
                      .filter(Boolean)
                      .join(" · ") || "Tizimdagi mas’ul"}
                  </p>
                  <p className="mt-2 text-sm">
                    <span className="font-medium">Nega aynan u: </span>
                    {item.selection_basis}
                  </p>
                  <p className="mt-1 rounded bg-muted p-2 text-sm text-foreground">{item.proposed_question}</p>
                  <Button
                    className="mt-3"
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setSelected(item);
                      setQuestion(item.proposed_question);
                      setErr(null);
                    }}
                  >
                    Savolni ko‘rib chiqish
                  </Button>
                </div>
              </div>
            </article>
          ))}
        </div>
      ) : (
        <p className="mt-4 rounded-xl border border-dashed border-border p-4 text-sm text-muted-foreground">
          AI hozircha aniq va ruxsat etilgan mas’ulni topmadi. Noaniq yoki ommaviy so‘rov yuborilmaydi.
        </p>
      )}

      {selected ? (
        <div className="mt-4 rounded-xl border border-border bg-muted/60 p-3">
          <div className="flex items-center justify-between gap-2">
          <p className="text-sm font-semibold text-foreground">Ko‘rib chiqish: {selected.recipient.full_name}</p>
            <Button size="sm" variant="ghost" aria-label="Previewni yopish" onClick={() => setSelected(null)}>
              <MSIcon name="close" className="h-4 w-4" />
            </Button>
          </div>

          <Textarea
            className="mt-3 bg-background"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            aria-label="Yuboriladigan savol"
            rows={3}
          />

          <div className="mt-3 max-w-xs">
            <label className="text-xs font-medium text-muted-foreground" htmlFor="request-due">
              Javob muddati (ixtiyoriy)
            </label>
            <Input id="request-due" type="datetime-local" value={dueAt} onChange={(e) => setDueAt(e.target.value)} />
          </div>

          {err ? (
            <p role="alert" className="mt-2 text-sm text-destructive">
              {err}
            </p>
          ) : null}

          <div className="mt-3 flex justify-end gap-2">
            <Button size="sm" variant="outline" onClick={() => setSelected(null)}>
              Bekor qilish
            </Button>
            <Button
              size="sm"
              loading={create.isPending}
              disabled={!question.trim()}
              onClick={() => create.mutate()}
            >
              <MSIcon name="send" className="mr-1 h-4 w-4" />
              Faqat shu xodimga yuborish
            </Button>
          </div>
        </div>
      ) : null}
    </section>
  );
}
