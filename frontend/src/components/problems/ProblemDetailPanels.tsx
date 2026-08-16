"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { problemsApi } from "@hokimiyat/shared/api";
import type { EligibleProblemLeader, ProblemCase, ProblemInformationRequest, ProblemMessage, ProblemRoute, ProblemTimelineEvent } from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { MSIcon } from "@/components/ui/ms-icon";
import { useAuthStore } from "@/store/authStore";
import { formatProblemDate, SeverityBadge } from "./problem-shared";

const apiError = (e: unknown) =>
  (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail ?? "Amalni bajarib bo‘lmadi.";
const idempotencyKey = () =>
  typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`;

const avatar = (person?: { avatar_url?: string | null; full_name?: string }) =>
  person?.avatar_url ? (
    <img src={person.avatar_url} alt="" className="h-9 w-9 rounded-full object-cover" />
  ) : (
    <div className="flex h-9 w-9 items-center justify-center rounded-full bg-primary/10 text-xs font-bold text-primary">
      {(person?.full_name || "?").slice(0, 1)}
    </div>
  );

export function ReporterProfileCard({ problem }: { problem: ProblemCase }) {
  const r = problem.reporter;

  return (
    <section className="rounded-2xl border border-border bg-card p-4">
      <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">Murojaat qilgan xodim</p>
      <div className="mt-3 flex items-center gap-3">
        {avatar(r)}
        <div>
          <p className="font-semibold text-foreground">{r.full_name}</p>
          <p className="text-sm text-muted-foreground">
            {[r.job_title, r.department_name].filter(Boolean).join(" · ") || "Xodim"}
          </p>
        </div>
      </div>
    </section>
  );
}

export function WhyChainTimeline({ steps = [] }: { steps?: ProblemCase["why_steps"] }) {
  return (
    <section className="rounded-2xl border border-border bg-card p-4">
      <h2 className="font-semibold text-foreground">AI sabablar zanjiri</h2>
      <p className="mt-1 text-sm text-muted-foreground">
        AI 3–5 ta bosqichda savollar beradi va dalillar yetarli bo‘lguncha davom etadi.
      </p>

      <ol className="mt-4 space-y-4 border-l-2 border-primary/25 pl-5">
        {steps?.length ? (
          steps.map((step) => (
            <li key={step.id} className="relative">
              <span
                className={`absolute -left-[30px] flex h-5 w-5 items-center justify-center rounded-full text-[10px] font-bold ${
                  step.answer ? "bg-primary/10 text-primary" : "bg-amber-100 text-amber-800"
                }`}
              >
                {step.level}
              </span>
              <p className="font-medium text-foreground">{step.question}</p>
              {step.question_goal ? <p className="mt-1 text-xs text-muted-foreground">Maqsad: {step.question_goal}</p> : null}
              {step.answer ? (
                <div className="mt-2 rounded-lg bg-muted/60 p-3 text-sm text-foreground">
                  <span className="font-medium">Javob: </span>
                  {step.answer}
                  <p className="mt-1 text-xs text-muted-foreground">
                    {step.answer_author?.full_name || "—"} · {formatProblemDate(step.answered_at)}
                  </p>
                </div>
              ) : (
                <p className="mt-2 text-sm font-medium text-amber-700">Javob kutilmoqda</p>
              )}
            </li>
          ))
        ) : (
          <li className="text-sm text-muted-foreground">AI tahlilni boshlagach savollar shu yerda paydo bo‘ladi.</li>
        )}
      </ol>
    </section>
  );
}

export function PendingRespondentsPanel({ problemId, requests = [] }: { problemId: string; requests?: ProblemInformationRequest[] }) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState<string | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: ["problem", problemId] });

  if (!requests.length)
    return (
      <section className="rounded-2xl border border-border bg-card p-4">
        <h2 className="font-semibold text-foreground">Kutilayotgan javoblar</h2>
        <p className="mt-2 text-sm text-muted-foreground">Ochiq axborot so‘rovlari hozircha yo‘q.</p>
      </section>
    );

  return (
    <section className="rounded-2xl border border-border bg-card p-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-semibold text-foreground">Kutilayotgan javoblar</h2>
          <p className="text-sm text-muted-foreground">
            Rahbar ko‘radi, ammo javob kelmasa ham muammo yashirilmaydi.
          </p>
        </div>
        <span className="rounded-full bg-amber-100 px-2 py-1 text-xs font-semibold text-amber-800">
          {requests.length}
        </span>
      </div>

      <div className="mt-3 divide-y divide-border/40">
        {requests.map((request) => (
          <div key={request.id} className="py-3 first:pt-0">
            <div className="flex gap-3">
              {avatar(request.recipient)}
              <div className="min-w-0 flex-1">
                <p className="font-medium text-foreground">{request.recipient.full_name}</p>
                <p className="text-xs text-muted-foreground">
                  {[request.recipient.job_title, request.recipient.department_name].filter(Boolean).join(" · ")}
                </p>
                <p className="mt-2 text-sm text-foreground">{request.question}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  Sabab: {request.reason || "Jarayondagi vakolati"} · Muddat: {formatProblemDate(request.due_at)} ·{" "}
                  {request.delivery_status || "ilova orqali yuborilgan"}
                </p>
                <div className="mt-2 flex gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busy === request.id}
                    onClick={async () => {
                      setBusy(request.id);
                      try {
                        await problemsApi.remind(problemId, request.id);
                      } finally {
                        setBusy(null);
                        refresh();
                      }
                    }}
                  >
                    Eslatish
                  </Button>
                </div>
              </div>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

export function ProblemConversation({ problemId }: { problemId: string }) {
  const qc = useQueryClient();
  const [content, setContent] = useState("");
  const [error, setError] = useState<string | null>(null);

  const messages = useQuery({
    queryKey: ["problem-messages", problemId],
    queryFn: () => problemsApi.messages(problemId).then((r) => r.data as ProblemMessage[] | { items: ProblemMessage[] }),
  });
  const items = Array.isArray(messages.data) ? messages.data : messages.data?.items ?? [];

  const send = useMutation({
    mutationFn: () =>
      problemsApi.sendMessage(problemId, {
        body: content.trim(),
        idempotency_key: idempotencyKey(),
      }),
    onSuccess: () => {
      setContent("");
      qc.invalidateQueries({ queryKey: ["problem-messages", problemId] });
      qc.invalidateQueries({ queryKey: ["problem", problemId] });
    },
    onError: (e) => setError(apiError(e)),
  });

  return (
    <section className="rounded-2xl border border-border bg-card p-4">
      <h2 className="font-semibold text-foreground">Muammo bo‘yicha yozishma</h2>
      <p className="mt-1 text-sm text-muted-foreground">
        Bu yozishma faqat ushbu muammo kontekstida saqlanadi.
      </p>
      <div className="mt-4 max-h-96 space-y-3 overflow-y-auto">
        {messages.isLoading ? <p className="text-sm text-muted-foreground">Yuklanmoqda…</p> : null}
        {items.length ? (
          items.map((message) => (
            <article key={message.id} className="flex gap-3">
              <div className="shrink-0">{avatar(message.author)}</div>
              <div className="min-w-0 rounded-lg bg-muted/60 px-3 py-2">
                <p className="text-sm font-medium text-foreground">{message.author.full_name}</p>
                <p className="mt-1 whitespace-pre-wrap text-sm text-foreground">{message.content}</p>
                <p className="mt-1 text-xs text-muted-foreground">{formatProblemDate(message.created_at)}</p>
              </div>
            </article>
          ))
        ) : (
          <p className="py-4 text-center text-sm text-muted-foreground">Hozircha yozishma yo‘q.</p>
        )}
      </div>

      <div className="mt-4 space-y-2 border-t border-border/40 pt-3">
        <Textarea
          aria-label="Yangi xabar"
          value={content}
          onChange={(e) => setContent(e.target.value)}
          placeholder="Savol, aniqlik yoki yechim bo‘yicha yozing…"
          rows={3}
        />
        {error ? <p role="alert" className="text-xs text-destructive">{error}</p> : null}
        <div className="flex justify-end">
          <Button size="sm" loading={send.isPending} disabled={!content.trim()} onClick={() => send.mutate()}>
            <MSIcon name="send" className="mr-1 h-4 w-4"/>
            Yuborish
          </Button>
        </div>
      </div>
    </section>
  );
}

export function ProblemRouteTrail({ problemId, initialRoutes }: { problemId: string; initialRoutes?: ProblemRoute[] }) {
  const routes = useQuery({
    queryKey: ["problem-routes", problemId],
    queryFn: () => problemsApi.routes(problemId).then((r) => r.data as ProblemRoute[]),
    initialData: initialRoutes,
  });
  const items = routes.data ?? [];

  return (
    <section className="rounded-2xl border border-border bg-card p-4">
      <h2 className="font-semibold text-foreground">Boshqaruv zanjiri</h2>
      <div className="mt-3 space-y-3">
        {items.length ? (
          items.map((route) => (
            <div key={route.id} className="flex gap-3 text-sm text-foreground">
              <div className="mt-1 h-2.5 w-2.5 shrink-0 rounded-full bg-primary" />
              <div>
                <p>
                  <span className="font-medium">{route.from_leader?.full_name || "Xodim"}</span>
                  <MSIcon name="arrow_forward" className="mx-1 inline h-3.5 w-3.5 text-primary" />
                  <span className="font-medium">{route.to_leader.full_name}</span>
                </p>
                <p className="text-xs text-muted-foreground">
                  {formatProblemDate(route.created_at)} {route.status === "active" ? "· Joriy qabul qiluvchi" : ""}
                </p>
              </div>
            </div>
          ))
        ) : (
          <p className="text-sm text-muted-foreground">Rahbarga yuborilganda yo‘nalish tarixi paydo bo‘ladi.</p>
        )}
      </div>
    </section>
  );
}

export function ProblemTimeline({ problemId }: { problemId: string }) {
  const timeline = useQuery({
    queryKey: ["problem-timeline", problemId],
    queryFn: () => problemsApi.timeline(problemId).then((r) => r.data as ProblemTimelineEvent[]),
  });

  return (
    <section className="rounded-2xl border border-border bg-card p-4">
      <h2 className="font-semibold text-foreground">Audit tarixi</h2>
      <div className="mt-3 space-y-3">
        {timeline.isLoading ? <p className="text-sm text-muted-foreground">Yuklanmoqda…</p> : null}
        {timeline.data?.length ? (
          timeline.data.map((event) => (
            <div key={event.id} className="border-l-2 border-primary/30 pl-3">
              <p className="text-sm font-medium text-foreground">{event.title}</p>
              {event.description ? <p className="text-xs text-muted-foreground">{event.description}</p> : null}
              <p className="mt-1 text-xs text-muted-foreground">
                {event.actor?.full_name ? `${event.actor.full_name} · ` : ""}
                {formatProblemDate(event.created_at)}
              </p>
            </div>
          ))
        ) : (
          <p className="text-sm text-muted-foreground">Hodisalar qayd etilgach bu yerda ko‘rinadi.</p>
        )}
      </div>
    </section>
  );
}

function LeaderPicker({
  problemId,
  selected,
  onChange,
}: {
  problemId: string;
  selected: string;
  onChange: (id: string) => void;
}) {
  const leaders = useQuery({
    queryKey: ["problem-leaders", problemId],
    queryFn: () =>
      problemsApi
        .eligibleLeaders(problemId)
        .then((r) => r.data as EligibleProblemLeader[] | { items: EligibleProblemLeader[] }),
  });
  const items = Array.isArray(leaders.data) ? leaders.data : leaders.data?.items ?? [];

  return (
    <div className="space-y-2">
      {leaders.isLoading ? <p className="text-sm text-muted-foreground">Mos rahbarlar aniqlanmoqda…</p> : null}
      {items.map((leader) => (
        <label
          key={leader.id}
          className={`flex cursor-pointer items-center gap-3 rounded-lg border border-border p-3 ${
            selected === leader.id ? "border-primary bg-primary/10" : ""
          }`}
        >
          <input type="radio" name="problem-leader" checked={selected === leader.id} onChange={() => onChange(leader.id)} />
          {avatar(leader)}
          <span className="min-w-0 flex-1">
            <b className="block text-sm text-foreground">
              {leader.full_name}
              {leader.is_default ? <span className="ml-1 text-xs font-normal text-primary">Tavsiya etiladi</span> : null}
            </b>
            <span className="block text-xs text-muted-foreground">
              {[leader.job_title, leader.department_name, leader.relationship_label].filter(Boolean).join(" · ")}
            </span>
          </span>
        </label>
      ))}
    </div>
  );
}

export function ProblemActions({ problem }: { problem: ProblemCase }) {
  const qc = useQueryClient();
  const router = useRouter();
  const me = useAuthStore((state) => state.user);

  const isReporter = problem.reporter.id === me?.id;
  const isCurrentLeader = problem.current_leader?.id === me?.id;
  const canManage = Boolean(me && (me.role === "super_admin" || isReporter || isCurrentLeader || problem.selected_leader_id === me.id));

  const [mode, setMode] =
    useState<"submit" | "resolve" | "escalate" | "council" | "reopen" | null>(null);
  const [leaderId, setLeaderId] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [editOpen, setEditOpen] = useState(false);
  const [editTitle, setEditTitle] = useState(problem.title);
  const [editDescription, setEditDescription] = useState(problem.description);
  const [editImpact, setEditImpact] = useState(problem.impact || "");

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["problem", problem.id] });
    qc.invalidateQueries({ queryKey: ["leader-problems"] });
  };

  const mutate = useMutation({
    mutationFn: async () => {
      const expected_version = problem.version ?? 0;
      if (mode === "submit")
        return problemsApi.submitToLeader(problem.id, {
          leader_id: leaderId,
          expected_version,
          idempotency_key: idempotencyKey(),
        });
      if (mode === "escalate")
        return problemsApi.escalate(problem.id, {
          leader_id: leaderId,
          summary: note.trim() || "Muammo bo‘yicha yuqori rahbar qarori talab qilinadi.",
          expected_version,
          idempotency_key: idempotencyKey(),
        });
      if (mode === "resolve")
        return problemsApi.resolve(problem.id, { resolution_note: note, expected_version });
      if (mode === "reopen")
        return problemsApi.requestReopen(problem.id, { reason: note, expected_version });
      return problemsApi.routeToCouncil(problem.id, {
        question: note.trim() || "Muammoni mavjud dalillar va kutilayotgan javoblar asosida ko‘rib chiqing.",
        expected_version,
      });
    },
    onSuccess: () => {
      refresh();
      setMode(null);
      setNote("");
      setLeaderId("");
    },
    onError: (e) => setError(apiError(e)),
  });

  const edit = useMutation({
    mutationFn: () => problemsApi.update(problem.id, {
      title: editTitle.trim(),
      initial_description: editDescription.trim(),
      impact_description: editImpact.trim() || undefined,
      expected_version: problem.version ?? 0,
    }),
    onSuccess: () => {
      setEditOpen(false);
      refresh();
    },
    onError: (e) => setError(apiError(e)),
  });
  const remove = useMutation({
    mutationFn: () => problemsApi.remove(problem.id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["problems"] });
      router.replace("/problems");
    },
    onError: (e) => setError(apiError(e)),
  });

  const leaderRequired = mode === "submit" || mode === "escalate";
  const title =
    mode === "submit"
      ? "Rahbarga yuborish"
      : mode === "escalate"
        ? "Yuqori rahbarga yuborish"
        : mode === "resolve"
          ? "Muammoni hal qilish"
          : mode === "reopen"
            ? "Qayta ochishni so‘rash"
            : "AI Kengashga yo‘naltirish";

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {canManage ? (
          <>
            <Button variant="outline" onClick={() => setEditOpen(true)}>
              <MSIcon name="edit" className="mr-1 h-4 w-4" />
              Tahrirlash
            </Button>
            <Button variant="outline" className="text-destructive hover:text-destructive" loading={remove.isPending} onClick={() => {
              if (window.confirm("Bu muammoli vaziyatni o‘chirishni tasdiqlaysizmi?")) remove.mutate();
            }}>
              <MSIcon name="delete" className="mr-1 h-4 w-4" />
              O‘chirish
            </Button>
          </>
        ) : null}
        {isCurrentLeader ? (
          <Button onClick={() => setMode("council")}>
            <MSIcon name="groups" className="mr-1 h-4 w-4" />
            AI Kengashga yo‘naltirish
          </Button>
        ) : null}
        {isReporter &&
        ["ready_to_send", "ready_to_send_with_pending", "root_cause_ready", "reporter_review", "awaiting_leader_selection"].includes(
          problem.status,
        ) ? (
          <Button variant="outline" onClick={() => setMode("submit")}>
            <MSIcon name="forward_to_inbox" className="mr-1 h-4 w-4" />
            Rahbarga yuborish
          </Button>
        ) : null}
        {isCurrentLeader ? (
          <>
            <Button variant="outline" onClick={() => setMode("resolve")}>
              <MSIcon name="task_alt" className="mr-1 h-4 w-4" />
              Hal bo‘ldi
            </Button>
            <Button variant="outline" onClick={() => setMode("escalate")}>
              <MSIcon name="north" className="mr-1 h-4 w-4" />
              Yuqori rahbarga yuborish
            </Button>
          </>
        ) : null}
        {isReporter && problem.status === "resolved" ? (
          <Button variant="outline" onClick={() => setMode("reopen")}>
            <MSIcon name="restart_alt" className="mr-1 h-4 w-4" />
            Qayta ochishni so‘rash
          </Button>
        ) : null}
      </div>

      <Dialog
        open={!!mode}
        onOpenChange={(open) => {
          if (!open) {
            setMode(null);
            setError(null);
          }
        }}
      >
        <DialogContent className="max-h-[90dvh] overflow-y-auto border-border bg-card">
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            <DialogDescription>
              {mode === "submit"
                ? "Rahbar AI xulosasi, dalillar, 5 Whys va kutilayotgan javoblarni ko‘radi."
                : mode === "escalate"
                  ? "Case ID o‘zgarmaydi. So‘nggi xulosa va dalillar keyingi rahbarga uzatiladi."
                  : mode === "resolve"
                    ? "Yechim izohi yoki dalil kiriting. Bu qaror auditda saqlanadi."
                    : mode === "reopen"
                      ? "Yangi dalil yoki o‘zgargan holatni yozing. Oldingi qaror auditda saqlanadi."
                      : "AI Kengash barcha mavjud va kutilayotgan dalillarni ochiq ko‘rsatgan holda Decision Case yaratadi."}
            </DialogDescription>
          </DialogHeader>

          {leaderRequired ? <LeaderPicker problemId={problem.id} selected={leaderId} onChange={setLeaderId} /> : null}

          {mode !== "submit" ? (
            <Textarea
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder={
                mode === "resolve"
                  ? "Qanday hal qilindi? Dalil yoki bog‘langan amalni yozing…"
                  : mode === "reopen"
                    ? "Qanday yangi dalil yoki holat paydo bo‘ldi?"
                    : mode === "escalate"
                      ? "So‘nggi xulosa (ixtiyoriy)"
                      : "Kengashga beriladigan savol (ixtiyoriy)"
              }
            />
          ) : (
            <div className="rounded-lg bg-muted/60 p-3 text-sm text-foreground">
              <b>Yuborish preview’i</b>
              <p className="mt-1">{problem.executive_summary || "AI xulosasi hali shakllanmoqda."}</p>
              <p className="mt-2 text-xs text-muted-foreground">
                {problem.why_steps?.length || 0} ta savol · {problem.files?.length || 0} ta fayl · {problem.pending_requests?.length || 0} ta javob kutilmoqda
              </p>
            </div>
          )}

          {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}

          <DialogFooter>
            <Button variant="outline" onClick={() => setMode(null)}>
              Bekor qilish
            </Button>
            <Button
              loading={mutate.isPending}
              disabled={(leaderRequired && !leaderId) || ((mode === "resolve" || mode === "reopen") && !note.trim())}
              onClick={() => mutate.mutate()}
            >
              {mode === "resolve"
                ? "Dalil bilan yopish"
                : mode === "council"
                  ? "Kengashni boshlash"
                  : mode === "reopen"
                    ? "So‘rov yuborish"
                    : "Tasdiqlab yuborish"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={editOpen} onOpenChange={setEditOpen}>
        <DialogContent className="max-w-2xl border-border bg-card">
          <DialogHeader>
            <DialogTitle>Muammoli vaziyatni tahrirlash</DialogTitle>
            <DialogDescription>Yangilangan ma’lumotlar versiya nazorati bilan saqlanadi.</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <Input value={editTitle} onChange={(event) => setEditTitle(event.target.value)} placeholder="Sarlavha" />
            <Textarea value={editDescription} onChange={(event) => setEditDescription(event.target.value)} rows={6} placeholder="Vaziyat tafsiloti" />
            <Textarea value={editImpact} onChange={(event) => setEditImpact(event.target.value)} rows={3} placeholder="Hozirgi ta’sir (ixtiyoriy)" />
          </div>
          {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}
          <DialogFooter>
            <Button variant="outline" onClick={() => setEditOpen(false)}>Bekor qilish</Button>
            <Button loading={edit.isPending} disabled={editTitle.trim().length < 3 || editDescription.trim().length < 10} onClick={() => edit.mutate()}>
              Saqlash
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
