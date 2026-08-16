"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { problemsApi } from "@hokimiyat/shared/api";
import type {
  ProblemCase,
  ProblemInformationRequest,
  ProblemListResponse,
} from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { MSIcon } from "@/components/ui/ms-icon";
import { formatProblemDate, ProblemCard } from "@/components/problems/problem-shared";

function RequestsPanel({ requests }: { requests: ProblemInformationRequest[] }) {
  const qc = useQueryClient();
  const [answering, setAnswering] = useState<string | null>(null);
  const [text, setText] = useState("");

  const answer = useMutation({
    mutationFn: (request: ProblemInformationRequest) =>
      problemsApi.answerRequest(request.id, {
        text: text.trim(),
        expected_version: request.problem_version ?? 0,
      }),
    onSuccess: () => {
      setAnswering(null);
      setText("");
      qc.invalidateQueries({ queryKey: ["problem-requests"] });
      qc.invalidateQueries({ queryKey: ["problems"] });
    },
  });

  if (!requests.length) {
    return (
    <Card className="border-dashed border-border bg-card">
        <CardContent className="p-5 text-sm text-muted-foreground text-center">
          Sizdan hozircha qo‘shimcha ma’lumot kutilmayapti.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-3">
      {requests.map((request) => (
        <Card
          key={request.id}
          className="border border-border bg-card"
        >
          <CardContent className="space-y-3 p-4">
            <div className="flex gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-amber-100 text-amber-800">
                <MSIcon name="help" className="h-5 w-5" />
              </div>
              <div className="min-w-0 flex-1">
                <p className="font-medium text-foreground">{request.question}</p>
                <p className="mt-1 text-sm text-muted-foreground">
                  Nega sizdan so‘ralmoqda: {request.reason || "Bunday jarayondagi vakolatingiz sababli"}
                </p>
                <p className="mt-1.5 text-xs text-muted-foreground/80">
                  Muddat: {formatProblemDate(request.due_at)} · {request.status === "overdue" ? "Muddati o‘tgan" : "Javob kutilmoqda"}
                </p>
              </div>
            </div>

            {answering === request.id ? (
              <div className="space-y-2 border-t border-border pt-3">
                <Textarea
                  value={text}
                  onChange={(event) => setText(event.target.value)}
                  placeholder="Tasdiqlangan fakt, sana va mavjud dalillarni yozing…"
                  rows={4}
                />
                <div className="flex gap-2">
                  <Button size="sm" loading={answer.isPending} disabled={!text.trim()} onClick={() => answer.mutate(request)}>
                    Javobni yuborish
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => setAnswering(null)}>
                    Bekor qilish
                  </Button>
                </div>
              </div>
            ) : (
              <div className="flex flex-wrap gap-2 pt-1">
                <Button size="sm" onClick={() => setAnswering(request.id)}>
                  Javob berish
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    problemsApi
                      .declineRequest(request.id, {
                        reason: "Mening vakolatimga kirmaydi",
                        expected_version: request.problem_version ?? 0,
                      })
                      .then(() => qc.invalidateQueries({ queryKey: ["problem-requests"] }))
                  }
                >
                  Vakolatim emas
                </Button>
              </div>
            )}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

function TopTabs({
  active,
  count,
  onChange,
}: {
  active: "mine" | "requests";
  count: number;
  onChange: (value: "mine" | "requests") => void;
}) {
  return (
      <div className="mt-5 flex gap-2 border-b border-border" role="tablist" aria-label="Vaziyatlar filtri">
      <button
        type="button"
        role="tab"
        onClick={() => onChange("mine")}
        aria-selected={active === "mine"}
        className={`border-b-2 px-4 py-2 text-sm font-semibold transition ${
          active === "mine" ? "border-primary text-primary" : "border-transparent text-muted-foreground"
        }`}
      >
        Mening holatlarim
      </button>
      <button
        type="button"
        role="tab"
        onClick={() => onChange("requests")}
        aria-selected={active === "requests"}
        className={`border-b-2 px-4 py-2 text-sm font-semibold transition ${
          active === "requests"
            ? "border-primary text-primary"
            : "border-transparent text-muted-foreground"
        }`}
      >
        Mendan ma’lumot kutilmoqda {count ? `(${count})` : ""}
      </button>
    </div>
  );
}

export default function ProblemsPage() {
  const router = useRouter();
  const [tab, setTab] = useState<"mine" | "requests">("mine");
  const mine = useQuery({
    queryKey: ["problems", "mine"],
    queryFn: () => problemsApi.mine().then((r) => r.data as ProblemCase[] | ProblemListResponse),
  });
  const requests = useQuery({
    queryKey: ["problem-requests"],
    queryFn: () =>
      problemsApi.requestsMine().then(
        (r) => r.data as ProblemInformationRequest[] | { items: ProblemInformationRequest[] },
      ),
  });

  const requestItems = Array.isArray(requests.data)
    ? requests.data
    : requests.data?.items ?? [];
  const mineItems = Array.isArray(mine.data) ? mine.data : mine.data?.items ?? [];

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-5 sm:px-6">
      <div className="rounded-2xl border border-border bg-card p-4 sm:p-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div className="min-w-0">
            <p className="text-xs font-semibold uppercase tracking-[0.15em] text-muted-foreground">
              AI orqali nazoratli holatlar
            </p>
            <h1 className="mt-1 text-2xl font-bold">Muammolar</h1>
            <p className="mt-2 max-w-3xl text-sm text-muted-foreground">
              Fakt, dalil va ildiz sababni tartibli yig‘ing — xulosa tayyor bo‘lmaguncha rahbarga chiqmaydi.
            </p>
          </div>

          <Button
            onClick={() => router.push("/problems/new")}
            className="shrink-0"
          >
            <MSIcon name="add" className="mr-1 h-4 w-4" />
            Yangi muammoli vaziyat
          </Button>
        </div>

        <TopTabs
          active={tab}
          count={requestItems.length}
          onChange={setTab}
        />
      </div>

      <section className="mt-5 rounded-2xl border border-border bg-card p-3 sm:p-5">
        {tab === "mine" ? (
          mine.isLoading ? (
            <div className="space-y-3">
              <Skeleton className="h-28 w-full" />
              <Skeleton className="h-28 w-full" />
            </div>
          ) : mine.isError ? (
            <p role="alert" className="rounded-lg border border-destructive/30 p-4 text-sm text-destructive">
              Holatlarni yuklab bo‘lmadi. Sahifani yangilang.
            </p>
          ) : mineItems.length ? (
            <div className="grid gap-3 lg:grid-cols-2">
              {mineItems.map((problem) => (
                <ProblemCard
                  key={problem.id}
                  problem={problem}
                  onOpen={() => router.push(`/problems/${problem.id}`)}
                />
              ))}
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-border bg-muted/70 p-8 text-center">
              <MSIcon
                name="fact_check"
                className="mx-auto h-9 w-9 text-muted-foreground"
              />
              <h2 className="mt-3 font-semibold text-foreground">Hali muammoli vaziyat qayd etilmagan</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                Kuzatilgan muammo va dalillarni yozing, AI uni ketma-ket savollar bilan aniqlashtiradi.
              </p>
              <Button className="mt-4" variant="outline" onClick={() => router.push("/problems/new")}>
                Birinchi holatni yaratish
              </Button>
            </div>
          )
        ) : requests.isLoading ? (
          <Skeleton className="h-36 w-full" />
        ) : (
          <RequestsPanel requests={requestItems} />
        )}
      </section>
    </main>
  );
}
