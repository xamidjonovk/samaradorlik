"use client";

import { useParams, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { problemsApi } from "@hokimiyat/shared/api";
import type { ProblemCase } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { MSIcon } from "@/components/ui/ms-icon";
import {
  ProblemActions,
  ProblemConversation,
  PendingRespondentsPanel,
  ProblemRouteTrail,
  ProblemTimeline,
  ReporterProfileCard,
} from "@/components/problems/ProblemDetailPanels";
import { InformationRequestSuggestions } from "@/components/problems/InformationRequestSuggestions";
import { FiveWhysChat } from "@/components/problems/FiveWhysInterview";
import { ProblemStatusBadge, SeverityBadge, formatProblemDate } from "@/components/problems/problem-shared";

function ExecutiveSummary({ problem }: { problem: ProblemCase }) {
  return (
    <Card className="border-border bg-card">
      <CardContent className="space-y-3 p-4 sm:p-6">
        <div className="flex flex-wrap items-center gap-2">
          <SeverityBadge value={problem.severity} />
          <ProblemStatusBadge value={problem.status} />
          {problem.confidentiality === "restricted" ? (
            <span className="inline-flex items-center rounded-full bg-violet-100 px-2 py-1 text-xs font-semibold text-violet-800">
              <MSIcon name="lock" className="mr-1 inline h-3 w-3" /> Himoyalangan
            </span>
          ) : null}
        </div>

        <h1 className="text-2xl font-bold tracking-tight text-foreground">{problem.title}</h1>

        <p className="max-w-3xl whitespace-pre-wrap text-sm leading-6 text-muted-foreground">
          {problem.description}
        </p>

        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <span>Qayd etilgan: {formatProblemDate(problem.created_at)}</span>
          {problem.location ? (
            <span>
              <MSIcon name="location_on" className="mr-1 inline h-3.5 w-3.5" />
              {problem.location}
            </span>
          ) : null}
          {problem.linked_task_id ? (
            <span>
              <MSIcon name="assignment" className="mr-1 inline h-3.5 w-3.5" />
              Bog‘langan topshiriq
            </span>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}

function AnalysisPanel({ problem }: { problem: ProblemCase }) {
  return (
    <Card className="border-border bg-card">
      <CardContent className="space-y-3 p-4 sm:p-5">
        <h2 className="font-semibold text-foreground">AI xulosasi</h2>
        <p className="text-sm text-muted-foreground">
          {problem.executive_summary
            ? problem.executive_summary
            : "Tahlil davom etmoqda. AI faqat yig‘ilgan dalillarga tayangan xulosani ko‘rsatadi."}
        </p>

        {problem.root_cause ? (
          <section
            className={`rounded-lg border p-3 ${
              problem.root_cause.confidence === "supported"
                ? "border-emerald-200/50 bg-emerald-500/10"
                : problem.root_cause.confidence === "contested"
                  ? "border-red-200/50 bg-red-500/10"
                  : "border-amber-200/50 bg-amber-500/10"
            }`}
          >
              <p className="flex items-center gap-2 text-sm font-semibold text-foreground">
              <MSIcon name="account_tree" className="h-4 w-4" />
              Ildiz sabab
            </p>
            <p className="mt-2 text-sm text-foreground">{problem.root_cause.text}</p>
            <p className="mt-2 text-xs text-muted-foreground">Ishonch turi: {problem.root_cause.confidence}</p>
            {problem.root_cause.missing_information?.length ? (
              <p className="mt-2 text-xs text-muted-foreground">
                Yetishmayotgan ma’lumot: {problem.root_cause.missing_information.join("; ")}
              </p>
            ) : null}
          </section>
        ) : null}

        {problem.impact ? (
          <section className="rounded-lg border border-border bg-muted/70 p-3">
            <p className="text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">Hozirgi ta’sir</p>
            <p className="mt-1 text-sm text-foreground">{problem.impact}</p>
          </section>
        ) : null}

        <ProblemActions problem={problem} />
      </CardContent>
    </Card>
  );
}

function FilesPanel({ problem }: { problem: ProblemCase }) {
  return (
    <Card className="border-border bg-card">
      <CardContent className="space-y-2 p-4">
        <h2 className="font-semibold text-foreground">Asos fayllari</h2>
        {problem.files?.length ? (
          <ul className="space-y-2">
            {problem.files.map((file) => (
              <li key={file.id} className="flex items-center gap-2 rounded-lg bg-muted/70 p-2 text-sm">
                <MSIcon name="description" className="h-4 w-4 text-primary" />
                <span className="min-w-0 flex-1 truncate">{file.filename}</span>
                {file.url ? (
                  <a href={file.url} target="_blank" rel="noreferrer" aria-label={`${file.filename}ni ochish`}>
                    <MSIcon name="open_in_new" className="h-4 w-4 text-primary" />
                  </a>
                ) : null}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted-foreground">Fayl biriktirilmagan.</p>
        )}
      </CardContent>
    </Card>
  );
}

export default function ProblemDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();

  const query = useQuery({
    queryKey: ["problem", id],
    queryFn: () => problemsApi.get(id).then((r) => r.data as ProblemCase),
    enabled: !!id,
  });

  if (query.isLoading) {
    return (
      <main className="mx-auto max-w-6xl space-y-4 p-6">
        <Skeleton className="h-8 w-56" />
        <Skeleton className="h-44 w-full" />
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-72" />
          <Skeleton className="h-72" />
        </div>
      </main>
    );
  }

  if (query.isError || !query.data) {
    return (
      <main className="mx-auto w-full max-w-3xl px-4 py-8 text-center">
        <p role="alert" className="text-lg text-destructive">
          Muammoli vaziyat topilmadi yoki unga kirish huquqingiz yo‘q.
        </p>
        <Button className="mt-4" variant="outline" onClick={() => router.push("/problems")}>
          <MSIcon name="arrow_back" className="mr-1 h-4 w-4" />
          Muammolarga qaytish
        </Button>
      </main>
    );
  }

  const problem = query.data;

  return (
    <main className="mx-auto w-full max-w-6xl px-4 py-5 sm:px-6">
      <div className="mb-4 flex items-center justify-between gap-3">
        <Button size="sm" variant="ghost" onClick={() => router.push("/problems")}>
          <MSIcon name="arrow_back" className="mr-1 h-4 w-4" />
          Muammolar
        </Button>
        <ProblemActions problem={problem} />
      </div>

      <div className="space-y-5">
        <ExecutiveSummary problem={problem} />

        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
          <section className="space-y-5">
            <AnalysisPanel problem={problem} />
            <FiveWhysChat problem={problem} />
            <InformationRequestSuggestions problemId={problem.id} />
            <PendingRespondentsPanel problemId={problem.id} requests={problem.pending_requests} />
            <ProblemConversation problemId={problem.id} />
            <ProblemTimeline problemId={problem.id} />
          </section>

          <aside className="space-y-5">
            <ReporterProfileCard problem={problem} />
            <FilesPanel problem={problem} />
            <ProblemRouteTrail problemId={problem.id} initialRoutes={problem.routes} />
          </aside>
        </div>
      </div>
    </main>
  );
}
