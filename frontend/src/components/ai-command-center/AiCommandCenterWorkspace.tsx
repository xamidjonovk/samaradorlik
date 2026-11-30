"use client";

import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { aiCommandCenterApi, usersApi } from "@hokimiyat/shared/api";
import type {
  ActionProposal,
  CommandClaim,
  CouncilChatMessage,
  CommandEvidence,
  CouncilResult,
  DecisionCase,
  Mission,
  MissionSnapshot,
  ScenarioOption,
  User,
} from "@hokimiyat/shared/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { MSIcon } from "@/components/ui/ms-icon";
import { useAuthStore } from "@/store/authStore";

type CouncilFinding = {
  agent: string;
  statement: string;
  evidence_ids: string[];
  confidence: number;
  open_questions?: string[];
};

type CommandTimelineEvent = {
  id: string;
  type: string;
  rationale?: string;
  created_at: string;
};

type ScenarioCompareResponse =
  | ScenarioOption[]
  | { scenarios?: ScenarioOption[]; results?: ScenarioOption[]; options?: ScenarioOption[] };

type ActionPayload = {
  recipient_id?: string;
  text?: string;
  [key: string]: unknown;
};

type AgentDef = {
  key: "operations" | "finance" | "legal" | "critic" | "strategist";
  name: string;
  role: string;
  vibe: string;
  tone: string;
  badge: string;
  accent: string;
  focus: string;
  deliverable: string;
};

const AGENTS: readonly AgentDef[] = [
  {
    key: "operations",
    name: "Ijro agenti",
    role: "Topshiriq, muddat va yuklama",
    vibe: "chart",
    tone: "#3B82F6",
    badge: "Joriy ehtiyoj",
    accent: "from-blue-500/20 to-cyan-500/5",
    focus: "Topshiriq oqimi, muddat va ijrochi yuklamasi",
    deliverable: "Birinchi qadam va nazorat nuqtasi",
  },
  {
    key: "finance",
    name: "Resurs agenti",
    role: "Resurs, vaqt va byudjet bog‘lanishi",
    vibe: "wallet",
    tone: "#F59E0B",
    badge: "Iqtisodiy ta’sir",
    accent: "from-amber-500/20 to-yellow-500/5",
    focus: "Vaqt, resurs va kutiladigan foyda muvozanati",
    deliverable: "Eng tejamkor bajariladigan variant",
  },
  {
    key: "legal",
    name: "Yurist agent",
    role: "Me’yor, xavf va qoidalar",
    vibe: "gavel",
    tone: "#8B5CF6",
    badge: "Huquqiy nuqta",
    accent: "from-violet-500/25 to-fuchsia-500/5",
    focus: "Vakolat, tartib va rasmiy huquqiy asos",
    deliverable: "Majburiy tekshiruvlar ro‘yxati",
  },
  {
    key: "critic",
    name: "Tanqidchi agent",
    role: "Qarama-qarshi dalillarni izlaydi",
    vibe: "gpp_bad",
    tone: "#EF4444",
    badge: "Xavf indikator",
    accent: "from-rose-500/25 to-red-500/5",
    focus: "Zaif taxminlar, to‘siqlar va noxush oqibatlar",
    deliverable: "Xavfni kamaytiruvchi sinov",
  },
  {
    key: "strategist",
    name: "Strategik agent",
    role: "Xulosa va qaror variantlari",
    vibe: "psychology",
    tone: "#14B8A6",
    badge: "Chora rejasi",
    accent: "from-emerald-500/25 to-teal-500/5",
    focus: "Dalillarni yakuniy qaror va amaliy rejaga bog‘lash",
    deliverable: "Mas’ul, muddat va o‘lchanadigan natija",
  },
] as const;

const avatarOf = (name: string) =>
  name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");

const CASE_STATUS_LABELS: Record<string, string> = {
  intake: "Tahlil boshlanishi",
  council_review: "AI Kengashda",
  awaiting_approval: "Tasdiqlash kutilmoqda",
  mission_active: "Maqsadli reja ishlamoqda",
  closed: "Yakunlangan",
};

const TIMELINE_EVENT_LABELS: Record<string, string> = {
  case_created: "Ish yaratilgan",
  council_run_started: "Kengash ishga tushdi",
  council_run_failed: "Kengashda xatolik",
  council_completed: "Kengash yakunlandi",
  council_queued: "Kengash navbati",
  "run.queued": "Kengash navbati",
  "run.preparing": "Dalillar tayyorlanmoqda",
  "node.started": "Agentlar tahlil boshladi",
  "run.completed": "Kengash yakunlandi",
  "run.failed": "Kengashda xatolik",
  proposal_created: "Taklif tayyorlandi",
  action_confirm_requested: "Tasdiq so‘ralmoqda",
  action_confirmed: "Tasdiqlandi",
  action_executed: "Amal bajarildi",
  mission_created: "Reja tuzildi",
  mission_replanned: "Reja qayta ko‘rib chiqildi",
  mission_closed: "Reja yopildi",
  information_requested: "Qo‘shimcha ma’lumot so‘raldi",
  evidence_added: "Dalil qo‘shildi",
};

const CLAIM_TYPE_LABELS: Record<string, string> = {
  supported: "Tasdiqlangan",
  contested: "Tanqidiy",
  uncertain: "Noaniq",
  hypothesis: "G‘oya",
  speculative: "Taxminiy",
  unknown: "Noma’lum",
};

const proposalStatusLabel: Record<string, string> = {
  draft: "Loyiha",
  reviewing: "Ko‘rib chiqilmoqda",
  awaiting_approval: "Tasdiq kutilmoqda",
  succeeded: "Bajarildi",
  failed: "Bajarilmadi",
  expired: "Muddati tugagan",
  rejected: "Rad etilgan",
};

const idKey = () =>
  typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random()}`;

const errorText = (error: unknown) =>
  (error as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
  "Amalni bajarib bo‘lmadi.";

const fmtDateTime = (iso?: string | null) =>
  iso
    ? new Intl.DateTimeFormat("uz-UZ", {
        day: "2-digit",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
      }).format(new Date(iso))
    : "—";

const normalizeScenarios = (payload: ScenarioCompareResponse): ScenarioOption[] => {
  if (Array.isArray(payload)) return payload;
  return (
    payload.scenarios ??
    payload.results ??
    payload.options ??
    []
  );
};

const humanTimelineLabel = (value: string) =>
  TIMELINE_EVENT_LABELS[value] ?? value.replaceAll("_", " ");

const humanClaimType = (value: string) => CLAIM_TYPE_LABELS[value] ?? value;

function AgentRoster() {
  return (
    <section className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-muted/35 px-4 py-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-primary">Kengash tarkibi</p>
          <h2 className="mt-0.5 text-lg font-bold text-foreground">5 mustaqil AI mutaxassisi</h2>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/25 bg-emerald-500/10 px-2.5 py-1 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> Savolga tayyor
        </span>
      </div>
      <div className="grid gap-px bg-border sm:grid-cols-2 xl:grid-cols-5">
        {AGENTS.map((agent, index) => (
          <article key={agent.key} className="relative min-w-0 bg-card p-3.5">
            <div className={`pointer-events-none absolute inset-x-0 top-0 h-16 bg-gradient-to-br ${agent.accent}`} />
            <div className="relative flex items-start gap-2.5">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-xs font-bold text-white shadow-lg" style={{ backgroundColor: agent.tone }}>
                {avatarOf(agent.name)}
              </span>
              <div className="min-w-0">
                <p className="text-sm font-bold text-foreground">{agent.name}</p>
                <p className="mt-0.5 text-xs leading-4 text-muted-foreground">{agent.role}</p>
              </div>
            </div>
            <div className="relative mt-3 space-y-2 border-t border-border/70 pt-2.5 text-xs leading-5">
              <p className="text-foreground/80"><span className="font-semibold text-foreground">Ko‘radi:</span> {agent.focus}</p>
              <p className="text-primary"><span className="font-semibold">Natija:</span> {agent.deliverable}</p>
              <span className="inline-flex items-center gap-1 text-[11px] font-medium text-muted-foreground"><span className="text-primary">0{index + 1}</span> navbatdagi pozitsiya</span>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

function RecipientPicker({
  value,
  onChange,
  disabled,
}: {
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
}) {
  const users = useQuery({
    queryKey: ["ai-command-recipient-users"],
    queryFn: () => usersApi.list({ is_active: true }).then((response) => response.data as User[]),
    staleTime: 60_000,
  });

  const [search, setSearch] = useState("");
  const needle = search.trim().toLowerCase();
  const visible = (users.data ?? []).filter(
    (user) =>
      !needle ||
      `${user.full_name} ${user.job_title ?? ""} ${user.username ?? ""}`
        .toLowerCase()
        .includes(needle),
  );

  return (
    <div className="space-y-2">
      <Input
        aria-label="Qabul qiluvchi qidirish"
        value={search}
        onChange={(event) => setSearch(event.target.value)}
        placeholder="FIO yoki lavozim bo‘yicha qidiring"
      />
      <select
        aria-label="Aniq qabul qiluvchi xodim"
        className="h-10 w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
        disabled={disabled || users.isLoading}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">
          {users.isLoading
            ? "Xodimlar yuklanmoqda…"
            : visible.length
              ? "Qabul qiluvchini tanlang"
              : "Mos xodim topilmadi"}
        </option>
        {visible.map((user) => (
          <option key={user.id} value={user.id}>
            {user.full_name}
            {user.job_title ? ` — ${user.job_title}` : ""}
            {user.username ? ` (${user.username})` : ""}
          </option>
        ))}
      </select>
    </div>
  );
}

function CaseRail({
  cases,
  selectedId,
  onSelect,
  onNew,
}: {
  cases: DecisionCase[];
  selectedId?: string;
  onSelect: (id: string) => void;
  onNew: () => void;
}) {
  const count = cases.length;

  return (
    <aside className="relative flex min-h-0 flex-col border-b border-border bg-card text-foreground backdrop-blur-xl md:border-b-0 md:border-r md:bg-card">
      <div className="pointer-events-none absolute inset-x-0 top-0 h-20 bg-gradient-to-b from-primary/10 to-transparent" />
      <div className="relative flex items-center justify-between gap-2 border-b border-border p-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-primary">
            AI Kengash
          </p>
          <p className="mt-1 text-sm font-semibold text-foreground">Boshqaruv ishlar paneli</p>
          <p className="text-xs text-muted-foreground">Yangi ishlar: {count}</p>
        </div>
        <Button
          size="icon"
          variant="outline"
          aria-label="Yangi ish qo‘shish"
          onClick={onNew}
          className="border-primary/40 bg-primary/5 text-primary hover:bg-primary/10"
        >
          <MSIcon name="add" className="h-4 w-4" />
        </Button>
      </div>

      <div className="relative flex gap-2 overflow-x-auto px-3 pb-3 pt-2 md:block md:space-y-2 md:overflow-y-auto md:px-3 md:pb-4">
        {cases.length ? (
          cases.map((item) => {
            const selected = item.id === selectedId;
            const status = CASE_STATUS_LABELS[item.status] ?? item.status;
            return (
              <button
                key={item.id}
                onClick={() => onSelect(item.id)}
                className={`min-w-[240px] rounded-xl border p-3 text-left transition md:min-w-0 md:w-full ${
                  selected
                    ? "border-primary/90 bg-primary/10 text-foreground shadow-[0_16px_40px_-30px_rgba(57,106,255,0.45)]"
                    : "border-border bg-muted/60 text-foreground hover:border-primary/50 hover:bg-muted/70"
                }`}
              >
                <p className="line-clamp-2 text-sm font-semibold">{item.title}</p>
                <p className="mt-1 line-clamp-1 text-xs text-muted-foreground">
                  {item.summary || item.question}
                </p>
                <div className="mt-2 flex items-center justify-between text-[11px] text-muted-foreground">
                  <span>{status}</span>
                  <span className="inline-flex items-center rounded-full bg-muted px-2 py-0.5">
                    {item.confidence}% ishonch
                  </span>
                </div>
              </button>
            );
          })
        ) : (
          <p className="p-3 text-xs text-muted-foreground">Hali ish holati yo‘q.</p>
        )}
      </div>
    </aside>
  );
}

function VoiceComposer({ onTranscript }: { onTranscript: (value: string) => void }) {
  const [recording, setRecording] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const toggle = () => {
    if (recording) {
      setRecording(false);
      return;
    }

    const Speech =
      typeof window !== "undefined"
        ? ((window as unknown as {
            webkitSpeechRecognition?: new () => any;
            SpeechRecognition?: new () => any;
          }).SpeechRecognition ||
            (window as unknown as {
              webkitSpeechRecognition?: new () => any;
            }).webkitSpeechRecognition)
        : undefined;

    if (!Speech) {
      setNotice("Bu brauzer ovozli yozuvni qo‘llamaydi, matn orqali davom eting.");
      return;
    }

    const recognition = new Speech();
    recognition.lang = "uz-UZ";
    recognition.interimResults = true;

    recognition.onresult = (event: any) => {
      onTranscript(Array.from(event.results).map((item: any) => item[0].transcript).join(""));
    };
    recognition.onerror = () => {
      setRecording(false);
      setNotice("Ovoz yozib olishda xatolik. Qaytadan urinib ko‘ring.");
    };
    recognition.onend = () => setRecording(false);
    recognition.start();
    setRecording(true);
  };

  return (
    <div className="flex items-center gap-2">
      <Button
        type="button"
        size="icon"
        variant={recording ? "destructive" : "outline"}
        aria-label={recording ? "Ovoz yozishni to‘xtatish" : "Ovoz bilan yozish"}
        onClick={toggle}
      >
        <MSIcon name={recording ? "stop" : "mic"} className="h-4 w-4" />
      </Button>
      {notice ? <span className="max-w-60 text-xs text-muted-foreground">{notice}</span> : null}
    </div>
  );
}

function NewCaseDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (id: string) => void;
}) {
  const qc = useQueryClient();
  const [title, setTitle] = useState("");
  const [question, setQuestion] = useState("");
  const [sensitivity, setSensitivity] = useState<"internal" | "restricted" | "confidential">("internal");
  const [err, setErr] = useState<string | null>(null);

  const create = useMutation({
    mutationFn: () =>
      aiCommandCenterApi.createCase({
        title: title.trim(),
        question: question.trim(),
        sensitivity,
      }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["ai-cases"] });
      onCreated(res.data.id);
      onOpenChange(false);
      setTitle("");
      setQuestion("");
    },
    onError: (e) => setErr(errorText(e)),
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl rounded-2xl border-border bg-card">
        <DialogHeader>
          <DialogTitle>Yangi AI ishi</DialogTitle>
          <DialogDescription>
            Savol bitta oqimga yig‘iladi: dalil, Kengash, variant va tasdiqlangan amal.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="rounded-lg border border-border bg-muted/60 p-2.5">
            <Input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Ishning qisqa nomi"
            />
          </div>
          <div className="relative">
            <Textarea
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Rahbar savoli yoki maqsadini aniq yozing…"
              rows={6}
            />
            <div className="absolute right-2 bottom-2">
              <VoiceComposer onTranscript={setQuestion} />
            </div>
          </div>

          <div className="rounded-lg border border-border bg-muted/60 px-3 py-2 text-xs text-muted-foreground">
            <MSIcon name="auto_awesome" className="mr-1 inline h-4 w-4 text-primary" />
            AI ish oqimi avtomatik ravishda 1 ta dalil seti bilan boshlanadi; qo‘shimcha hujjatni istalgan vaqtda ulashing.
          </div>

          <div className="space-y-2">
            <p className="text-sm font-medium">Maxfiylik darajasi</p>
            <div className="flex flex-wrap gap-2" role="group" aria-label="Maxfiylik darajasi">
              {(["internal", "restricted", "confidential"] as const).map((value) => (
                <button
                  type="button"
                  key={value}
                  onClick={() => setSensitivity(value)}
                  className={`rounded-full border px-3 py-1 text-xs transition ${
                    sensitivity === value
                      ? "border-primary bg-primary/10 text-primary"
                      : "border-border hover:bg-muted/70 text-muted-foreground"
                  }`}
                >
                  {value === "internal" ? "Ichki" : value === "restricted" ? "Cheklangan" : "Maxfiy"}
                </button>
              ))}
            </div>
          </div>
        </div>

        {err ? <p role="alert" className="text-sm text-destructive">{err}</p> : null}

        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Bekor qilish
          </Button>
          <Button
            loading={create.isPending}
            disabled={title.trim().length < 3 || question.trim().length < 3}
            onClick={() => create.mutate()}
          >
            Ishni boshlash
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function InformationGapPanel({
  caseId,
  questions,
  onUpdate,
  onResynthesize,
}: {
  caseId: string;
  questions: string[];
  onUpdate: () => void;
  onResynthesize: () => void;
}) {
  const [mode, setMode] = useState<"self" | "employee">("self");
  const [answer, setAnswer] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [recipient, setRecipient] = useState("");
  const [question, setQuestion] = useState(questions[0] ?? "");
  const [proposal, setProposal] = useState<ActionProposal | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const recipients = useQuery({
    queryKey: ["ai-command-recipient-users"],
    queryFn: () => usersApi.list({ is_active: true }).then((response) => response.data as User[]),
    staleTime: 60_000,
  });

  const save = useMutation({
    mutationFn: async () => {
      if (!answer.trim() && !file) throw new Error("Javob yoki fayl kiriting");
      if (answer.trim()) await aiCommandCenterApi.addEvidence(caseId, { kind: "external", ref_type: "manual_link", ref_id: idKey(), label: "Rahbar javobi", excerpt: answer.trim() });
      if (file) await aiCommandCenterApi.uploadEvidenceFile(caseId, file);
    },
    onSuccess: () => { setAnswer(""); setFile(null); setErr(null); onUpdate(); },
    onError: (error) => setErr(errorText(error)),
  });

  const propose = useMutation({
    mutationFn: () => {
      if (!recipient || !question.trim()) throw new Error("Xodim va savolni tanlang");
      return aiCommandCenterApi.proposeAction(caseId, { action_type: "request_information", payload: { recipient_id: recipient, question: question.trim() }, idempotency_key: idKey() });
    },
    onSuccess: (res) => { setProposal(res.data as ActionProposal); setErr(null); },
    onError: (error) => setErr(errorText(error)),
  });

  const confirm = useMutation({
    mutationFn: () => aiCommandCenterApi.confirmAction(proposal!),
    onSuccess: (res) => { setProposal(res.data as ActionProposal); setErr(null); onUpdate(); },
    onError: (error) => setErr(errorText(error)),
  });

  const terminal = proposal && ["succeeded", "failed", "rejected", "expired"].includes(proposal.status);
  const proposedPayload = (proposal?.payload ?? {}) as { recipient_id?: string; question?: string };
  const selectedRecipient = recipients.data?.find((user) => user.id === (proposedPayload.recipient_id || recipient));

  return (
    <div className="mt-4 rounded-2xl border border-amber-300/60 bg-amber-50/80 p-4 dark:border-amber-400/30 dark:bg-amber-950/20">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-amber-700 dark:text-amber-300">Aniqlik kerak</p>
          <h3 className="mt-1 text-base font-bold text-foreground">Kengashga yana bir necha dalil kerak</h3>
          <p className="mt-1 text-sm text-muted-foreground">Savollarga javob bering yoki ularni tegishli xodimga yuboring. So‘ng xulosani qayta hisoblang.</p>
        </div>
        <Button size="sm" variant="outline" onClick={onResynthesize} className="border-primary/40 bg-background text-primary"><MSIcon name="refresh" className="mr-1 h-4 w-4" />Qayta sintez qilish</Button>
      </div>
      {questions.length ? <div className="mt-3 space-y-1.5"><p className="text-xs font-medium text-muted-foreground">Ochiq savollar</p>{questions.map((item, index) => <button key={`${item}-${index}`} type="button" onClick={() => setQuestion(item)} className="block w-full rounded-lg border border-amber-200 bg-background/80 px-3 py-2 text-left text-sm text-foreground transition hover:border-primary/50 dark:border-amber-400/20">{item}</button>)}</div> : null}
      <div className="mt-4 flex flex-wrap gap-2" role="tablist" aria-label="Ma’lumot berish usuli">
        <Button type="button" size="sm" variant={mode === "self" ? "default" : "outline"} onClick={() => setMode("self")}>O‘zim javob beraman</Button>
        <Button type="button" size="sm" variant={mode === "employee" ? "default" : "outline"} onClick={() => setMode("employee")}>Xodimdan so‘rayman</Button>
      </div>
      {mode === "self" ? (
        <div className="mt-3 grid gap-3 md:grid-cols-[1fr_260px]">
          <Textarea value={answer} onChange={(event) => setAnswer(event.target.value)} rows={4} placeholder="Savolga batafsil javob yozing…" />
          <div className="rounded-xl border border-dashed border-amber-300 bg-background/70 p-3 dark:border-amber-400/30"><label className="text-xs font-medium text-muted-foreground" htmlFor="council-evidence-file">Asos fayli</label><Input id="council-evidence-file" type="file" className="mt-2 h-auto py-2 text-xs" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />{file ? <p className="mt-2 truncate text-xs text-primary">{file.name}</p> : <p className="mt-2 text-xs text-muted-foreground">PDF, Word yoki rasm biriktiring.</p>}</div>
          <Button className="md:col-span-2 md:w-fit" loading={save.isPending} disabled={!answer.trim() && !file} onClick={() => save.mutate()}>Javob va dalilni saqlash</Button>
        </div>
      ) : (
        <div className="mt-3 space-y-3 rounded-xl border border-border bg-background/70 p-3"><RecipientPicker value={recipient} onChange={setRecipient} disabled={propose.isPending || confirm.isPending} /><Textarea value={question} onChange={(event) => setQuestion(event.target.value)} rows={3} placeholder="Xodimga beriladigan savol" /><Button loading={propose.isPending} disabled={!recipient || !question.trim()} onClick={() => propose.mutate()}>Savolni yuborishdan oldin ko‘rish</Button></div>
      )}
      {proposal ? <div className="mt-3 rounded-xl border border-primary/30 bg-background p-3"><p className="font-semibold text-foreground">Savol yuborish tasdig‘i</p><p className="mt-1 text-sm text-muted-foreground">Qabul qiluvchi: <span className="font-medium text-foreground">{selectedRecipient?.full_name || "Aniqlanmagan xodim"}</span>{selectedRecipient?.job_title ? ` — ${selectedRecipient.job_title}` : ""}</p><p className="mt-1 text-sm text-foreground">{proposedPayload.question || question}</p><p className="mt-2 text-xs text-muted-foreground">Holat: {proposalStatusLabel[proposal.status] ?? proposal.status}</p><Button className="mt-3" size="sm" loading={confirm.isPending} disabled={!proposal.dry_run.safe_to_confirm || !!terminal} onClick={() => confirm.mutate()}>Aniq shu xodimga yuborish</Button></div> : null}
      {err ? <p role="alert" className="mt-3 text-sm text-destructive">{err}</p> : null}
    </div>
  );
}

function CouncilPanel({
  caseId,
  claims,
  onUpdate,
}: {
  caseId: string;
  claims: CommandClaim[];
  onUpdate: () => void;
}) {
  const [result, setResult] = useState<CouncilResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [graphRunId, setGraphRunId] = useState<string | null>(null);

  const graphRun = useQuery({
    queryKey: ["ai-council-run", graphRunId],
    enabled: Boolean(graphRunId),
    queryFn: () => aiCommandCenterApi.councilRun(graphRunId!).then((response) => response.data as { status: string; result?: { findings?: Array<{ agent_key: string; position: string; claims?: Array<{ evidence_ids?: string[]; confidence?: string }> }>; synthesis?: CouncilResult["synthesis"] } }),
    refetchInterval: (query) => ["queued", "preparing", "analyzing", "critiquing", "synthesizing"].includes(query.state.data?.status ?? "") ? 1_000 : false,
  });

  useEffect(() => {
    const data = graphRun.data;
    if (!data?.result) return;
    const findings = (data.result.findings ?? []).map((item) => ({
      agent: item.agent_key,
      statement: item.position,
      evidence_ids: item.claims?.flatMap((claim) => claim.evidence_ids ?? []) ?? [],
      confidence: item.claims?.some((claim) => claim.confidence === "high") ? 80 : item.claims?.some((claim) => claim.confidence === "medium") ? 60 : 35,
      open_questions: [],
    }));
    setResult({ findings, synthesis: data.result.synthesis ?? { statement: "", confidence: 0 } } as CouncilResult);
    if (data.status === "failed") setErr("Kengash tahlili yakunlanmadi. Qayta urinib ko‘ring.");
  }, [graphRun.data]);

  const council = useMutation({
    mutationFn: () =>
      aiCommandCenterApi.createCouncilRun(caseId, {
        agent_keys: AGENTS.map((item) => item.key),
      }),
    onSuccess: (r) => {
      setGraphRunId(String(r.data.run_id));
      setResult(null);
      setErr(null);
      onUpdate();
    },
    onError: (error) => setErr(errorText(error)),
  });

  const findings = (result?.findings as CouncilFinding[] | undefined) ?? [];
  const synthesis = result?.synthesis;
  const gapQuestions = synthesis?.open_questions?.length
    ? synthesis.open_questions
    : synthesis && ((synthesis.confidence ?? 100) < 60 || /yetarli|ishonchli tasdiqlash|ma['’]lumot/i.test(synthesis.statement ?? ""))
      ? ["Xulosani tasdiqlovchi birlamchi manba yoki mas’ul javobi qaysi?"]
      : [];

  return (
    <section className="overflow-hidden rounded-2xl border border-border bg-card p-4">
      <div className="relative flex flex-wrap items-start justify-between gap-3 rounded-2xl bg-muted/60 p-3 backdrop-blur-sm">
        <div className="absolute inset-x-0 bottom-0 h-px bg-gradient-to-r from-transparent via-primary/40 to-transparent" />
        <div className="min-w-0">
          <p className="text-sm font-bold tracking-wide text-primary">
            AI Kengash
          </p>
          <h2 className="mt-1 text-2xl font-bold tracking-tight text-foreground">A’zolar pozitsiyalari</h2>
          <p className="mt-2 max-w-2xl text-[15px] leading-6 text-foreground/70">
            Har bir a’zo alohida fikr bildiradi — dalil, xavf va qarama-qarshi nuqtalar bir joyda ko‘rinadi.
          </p>
        </div>
        <Button
          loading={council.isPending || ["queued", "preparing", "analyzing", "critiquing", "synthesizing"].includes(graphRun.data?.status ?? "")}
          onClick={() => council.mutate()}
          className="shrink-0 border-primary/40 bg-primary/10 text-primary"
        >
          <MSIcon name="auto_awesome" className="mr-1 h-4 w-4" />
          Kengashni ishga tushirish
        </Button>
      </div>

      {err ? <p className="mt-3 text-sm text-destructive">{err}</p> : null}
      {graphRun.data && !result ? <p className="mt-3 text-sm text-muted-foreground" role="status">Kengashning real tahlili: {graphRun.data.status}</p> : null}

      <div className="mt-4 grid gap-4 md:grid-cols-2 2xl:grid-cols-3">
        {AGENTS.map((agent) => {
          const finding = findings.find((item) => item.agent === agent.key);
          const claim = claims.find((item) => item.statement === finding?.statement);
          const isLoading = council.isPending || ["queued", "preparing", "analyzing", "critiquing", "synthesizing"].includes(graphRun.data?.status ?? "");
          const confidence = finding ? finding.confidence ?? 0 : 0;
          const openQuestions = (finding as CouncilFinding | undefined)?.open_questions ?? [];
          const hasFinding = Boolean(finding);
          const findingStatement = finding?.statement ?? "";
          const findingConfidenceClass =
            confidence >= 80
              ? "from-emerald-500 to-emerald-300"
              : confidence >= 50
                ? "from-amber-500 to-amber-300"
                : "from-primary/80 to-primary/40";

          return (
            <article
              key={agent.key}
              className="group relative min-h-[254px] overflow-hidden rounded-2xl border border-border bg-card p-5 shadow-sm transition-all duration-300 hover:-translate-y-0.5 hover:border-primary/50 hover:shadow-lg"
            >
              <div
                className="pointer-events-none absolute inset-0 rounded-2xl"
                style={{
                  background: `linear-gradient(145deg, ${agent.tone}12 0%, transparent 55%, transparent 100%)`,
                  opacity: 0.6,
                }}
              />
              <div
                className={`pointer-events-none absolute inset-x-3 top-0 h-20 rounded-b-full bg-gradient-to-r ${agent.accent}`}
              />

              <header className="relative space-y-3">
                <div className="flex min-w-0 items-start gap-3">
                  <span
                    className="relative inline-flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl border border-white/50 font-bold text-base text-white shadow-lg"
                    style={{ backgroundColor: `${agent.tone}B3` }}
                  >
                    <span className="absolute inset-1 rounded-xl border border-white/40" />
                    {avatarOf(agent.name)}
                  </span>
                  <div className="min-w-0 flex-1 pt-0.5">
                    <p className="break-words text-base font-bold leading-6 text-foreground">{agent.name}</p>
                    <p className="mt-1 text-sm font-medium leading-5 text-foreground/75">{agent.role}</p>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2 border-t border-border/70 pt-3">
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-primary/25 bg-primary/10 px-2.5 py-1 text-xs font-semibold text-primary">
                    <MSIcon name={agent.vibe} className="h-4 w-4" aria-hidden="true" />
                    {agent.badge}
                  </span>
                  <span className="text-sm font-medium text-foreground/70">
                    {hasFinding ? "Hisob berildi" : isLoading ? "Kuzatmoqda" : "Ma’lumot to‘planmoqda"}
                  </span>
                </div>
              </header>

              <div className="relative mt-4 min-h-[92px] rounded-xl border border-border/70 bg-muted/35 p-3">
                {hasFinding ? (
                  <p className="text-[15px] leading-6 text-foreground">{findingStatement}</p>
                ) : isLoading ? (
                  <div className="space-y-2">
                    <Skeleton className="h-4 w-2/3" />
                    <Skeleton className="h-3 w-1/2" />
                  </div>
                ) : (
                  <p className="text-sm font-medium leading-6 text-foreground/70">
                    “Ishni ishga tushirgandan” so‘ng bu a’zo o‘z pozitsiyasini beradi.
                  </p>
                )}
              </div>

              <div className="relative mt-4 grid grid-cols-2 gap-2 text-sm">
                <span className="rounded-lg bg-primary/5 px-3 py-2 font-semibold text-foreground/80">
                  <span className="block text-xs font-medium text-foreground/60">Dalillar</span>
                  {finding?.evidence_ids?.length ?? 0}
                </span>
                <span className="rounded-lg bg-primary/5 px-3 py-2 font-semibold text-foreground/80">
                  <span className="block text-xs font-medium text-foreground/60">Ochiq savollar</span>
                  {openQuestions.length}
                </span>
              </div>
              <div className="mt-3 flex items-center gap-2">
                <span className="shrink-0 text-xs font-semibold text-foreground/65">Ishonch</span>
                <div className="h-2 flex-1 rounded-full bg-muted">
                <div
                  className={`h-full rounded-full bg-gradient-to-r ${findingConfidenceClass}`}
                  style={{ width: `${confidence}%` }}
                />
                </div>
                <span className="shrink-0 text-sm font-bold text-foreground">{confidence}%</span>
              </div>

              {claim ? (
                <p className="mt-3 border-t border-border/70 pt-3 text-sm font-medium text-primary">
                  <span className="font-medium">Xulosa turi:</span> {humanClaimType(claim.type)} · {claim.confidence}%
                </p>
              ) : null}
            </article>
          );
        })}
      </div>

      {synthesis ? (
        <div className="mt-4 rounded-xl border border-primary/30 bg-primary/5 p-3 backdrop-blur-sm">
          <p className="text-sm font-bold tracking-wide text-primary">
            Strategik sintez
          </p>
          <p className="mt-2 text-[15px] leading-6 text-foreground">{synthesis.statement}</p>
          {gapQuestions.length ? (
            <p className="mt-3 text-sm font-medium leading-6 text-primary">
              Ochiq savollar: {gapQuestions.join("; ")}
            </p>
          ) : null}
          {gapQuestions.length ? (
            <InformationGapPanel
              caseId={caseId}
              questions={gapQuestions}
              onUpdate={onUpdate}
              onResynthesize={() => council.mutate()}
            />
          ) : null}
        </div>
      ) : null}
    </section>
  );
}

function CouncilChatPanel({ caseId, onUpdate }: { caseId: string; onUpdate: () => void }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [replyTo, setReplyTo] = useState<CouncilChatMessage | null>(null);
  const [forwarded, setForwarded] = useState<CouncilChatMessage | null>(null);
  const [recipient, setRecipient] = useState("");
  const [scenarioOpen, setScenarioOpen] = useState(false);
  const [pendingReplyId, setPendingReplyId] = useState<string | null>(null);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [revealedReplyCount, setRevealedReplyCount] = useState(0);
  const [baseline, setBaseline] = useState("0");
  const [scenarioOptions, setScenarioOptions] = useState([
    { name: "", expected_delta: "0", confidence: "60" },
    { name: "", expected_delta: "0", confidence: "60" },
  ]);
  const [error, setError] = useState<string | null>(null);

  const messages = useQuery({
    queryKey: ["ai-council-messages", caseId],
    queryFn: () => aiCommandCenterApi.messages(caseId).then((response) => response.data as CouncilChatMessage[]),
    refetchInterval: pendingReplyId || activeRunId ? 1_000 : 10_000,
  });
  const activeRun = useQuery({
    queryKey: ["ai-council-chat-run", activeRunId],
    enabled: Boolean(activeRunId),
    queryFn: () => aiCommandCenterApi.councilRun(activeRunId!).then((response) => response.data as { status: string }),
    refetchInterval: (query) => ["queued", "preparing", "analyzing", "critiquing", "synthesizing"].includes(query.state.data?.status ?? "") ? 1_000 : false,
  });
  const refreshChat = () => {
    qc.invalidateQueries({ queryKey: ["ai-council-messages", caseId] });
    onUpdate();
  };
  const start = useMutation({
    mutationFn: () => aiCommandCenterApi.createCouncilRun(caseId, { agent_keys: AGENTS.map((agent) => agent.key) }),
    onSuccess: (response) => { setActiveRunId(String(response.data.run_id)); refreshChat(); },
    onError: (cause) => setError(errorText(cause)),
  });
  const send = useMutation({
    mutationFn: async () => {
      if (!text.trim() && !file) throw new Error("Xabar yoki fayl kiriting");
      const evidenceIds: string[] = [];
      if (file) {
        const uploaded = await aiCommandCenterApi.uploadEvidenceFile(caseId, file);
        if (uploaded.data?.id) evidenceIds.push(String(uploaded.data.id));
      }
      return aiCommandCenterApi.sendMessage(caseId, {
        text: text.trim() || `${file?.name} faylini tahlil qiling`,
        reply_to_id: replyTo?.id,
        reply_to_agent: replyTo?.sender_key,
        evidence_ids: evidenceIds,
        use_current_data: true,
        agent_keys: AGENTS.map((agent) => agent.key),
        provider_enabled: true,
      });
    },
    onSuccess: (response) => {
      setText(""); setFile(null); setReplyTo(null); setError(null);
      setPendingReplyId(String(response.data?.message_id ?? ""));
      setActiveRunId(response.data?.run_id ? String(response.data.run_id) : null);
      setRevealedReplyCount(0);
      refreshChat();
    },
    onError: (cause) => setError(errorText(cause)),
  });
  const forward = useMutation({
    mutationFn: () => aiCommandCenterApi.forwardMessage(caseId, {
      recipient_id: recipient,
      text: forwarded?.text || "",
      reply_to_id: forwarded?.id,
      idempotency_key: idKey(),
    }),
    onSuccess: () => { setForwarded(null); setRecipient(""); setError(null); refreshChat(); },
    onError: (cause) => setError(errorText(cause)),
  });
  const compare = useMutation({
    mutationFn: () => aiCommandCenterApi.compareScenarios(caseId, {
      baseline: Number(baseline) || 0,
      options: scenarioOptions.map((option) => ({
        name: option.name.trim(),
        expected_delta: Number(option.expected_delta) || 0,
        confidence: Math.max(0, Math.min(100, Number(option.confidence) || 0)),
      })),
      workload: {}, dependencies: [],
    }),
    onSuccess: () => { setScenarioOpen(false); setError(null); refreshChat(); },
    onError: (cause) => setError(errorText(cause)),
  });
  const items = messages.data ?? [];
  const byId = new Map(items.map((message) => [message.id, message]));
  const sequentialReplies = pendingReplyId
    ? items.filter((message) => message.reply_to_id === pendingReplyId && (message.kind === "agent" || message.kind === "synthesis"))
    : [];
  const failedReply = pendingReplyId
    ? items.find((message) => message.kind === "system" && message.reply_to_id === pendingReplyId)
    : undefined;

  useEffect(() => {
    if (failedReply) {
      setPendingReplyId(null);
      setError(failedReply.text);
    }
  }, [failedReply]);

  useEffect(() => {
    if (!pendingReplyId || !sequentialReplies.length) return;
    const timer = window.setInterval(() => {
      setRevealedReplyCount((current) => Math.min(current + 1, sequentialReplies.length));
    }, 650);
    return () => window.clearInterval(timer);
  }, [pendingReplyId, sequentialReplies.length]);

  useEffect(() => {
    if (sequentialReplies.length && revealedReplyCount >= sequentialReplies.length) {
      const timer = window.setTimeout(() => setPendingReplyId(null), 800);
      return () => window.clearTimeout(timer);
    }
  }, [revealedReplyCount, sequentialReplies.length]);

  useEffect(() => {
    if (activeRun.data?.status === "failed") {
      setError("Kengash tahlili yakunlanmadi. Qayta urinib ko‘ring.");
      setActiveRunId(null);
    } else if (activeRun.data && !["queued", "preparing", "analyzing", "critiquing", "synthesizing"].includes(activeRun.data.status)) setActiveRunId(null);
  }, [activeRun.data]);

  return (
    <section className="overflow-hidden rounded-2xl border border-border bg-card shadow-sm">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-muted/45 px-4 py-3">
        <div>
          <p className="font-bold text-foreground">AI Kengash guruhi</p>
          <p className="text-xs text-muted-foreground">5 agent · xabarlar va xulosalar doimiy saqlanadi</p>
        </div>
        <div className="flex -space-x-2" aria-label="Kengash agentlari">
          {AGENTS.map((agent) => <span key={agent.key} title={agent.name} className="flex h-8 w-8 items-center justify-center rounded-full border-2 border-card text-[10px] font-bold text-white" style={{ backgroundColor: agent.tone }}>{avatarOf(agent.name)}</span>)}
        </div>
      </header>

      <div className="min-h-[56dvh] space-y-3 bg-muted/20 p-3 sm:p-5 lg:min-h-[calc(100dvh-20rem)] lg:max-h-[calc(100dvh-20rem)] lg:overflow-y-auto">
        {messages.isLoading ? <div className="space-y-3"><Skeleton className="h-24 w-4/5"/><Skeleton className="ml-auto h-16 w-2/3"/></div> : null}
        {!messages.isLoading && !items.length ? (
          <div className="flex min-h-72 flex-col items-center justify-center text-center">
            <MSIcon name="forum" className="h-11 w-11 text-primary" />
            <p className="mt-3 font-semibold">Agentlar tahlilni boshlashga tayyor</p>
            <p className="mt-1 max-w-md text-sm text-muted-foreground">Agentlar mustaqil tahlil qiladi, critic dalillarni tekshiradi va yakuniy sintez tayyorlanadi.</p>
            <Button className="mt-4" loading={start.isPending} disabled={Boolean(activeRunId)} onClick={() => start.mutate()}><MSIcon name="auto_awesome" className="mr-1 h-4 w-4"/>Kengashni ishga tushirish</Button>
            {activeRun.data ? <p className="mt-3 text-sm text-muted-foreground" role="status">Kengash holati: {activeRun.data.status}</p> : null}
          </div>
        ) : null}
        {items.map((message) => {
          const sequentialIndex = sequentialReplies.findIndex((item) => item.id === message.id);
          if (sequentialIndex >= revealedReplyCount && sequentialIndex !== -1) return null;
          const own = message.kind === "user" || message.kind === "forwarded";
          const employee = message.kind === "employee";
          const agent = AGENTS.find((item) => item.key === message.sender_key) ?? AGENTS[4];
          const system = message.kind === "system";
          const replied = message.reply_to_id ? byId.get(message.reply_to_id) : undefined;
          return (
            <article key={message.id} className={`flex items-end gap-2 ${own ? "justify-end" : "justify-start"}`}>
              {!own ? <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-xs font-bold text-white" style={{ backgroundColor: employee ? "#64748B" : agent.tone }}>{employee ? avatarOf(message.sender_name || "Xodim") : avatarOf(agent.name)}</span> : null}
              <div className={`max-w-[88%] rounded-2xl px-3 py-2 shadow-sm sm:max-w-[76%] ${own ? "rounded-br-sm bg-primary text-primary-foreground" : system ? "border border-destructive/30 bg-destructive/5 text-foreground" : message.kind === "synthesis" ? "border border-emerald-300/50 bg-emerald-50 text-emerald-950 dark:bg-emerald-950/30 dark:text-emerald-50" : "rounded-bl-sm border border-border bg-card text-foreground"}`}>
                <p className={`text-xs font-semibold ${own ? "text-primary-foreground/75" : system ? "text-destructive" : "text-primary"}`}>{message.kind === "forwarded" ? `${message.recipient_name}ga yuborildi` : own ? "Siz" : system ? "Kengash tizimi" : employee ? message.sender_name || "Xodim javobi" : message.kind === "scenario" ? "Qaror laboratoriyasi" : message.kind === "synthesis" ? "Kengash xulosasi" : agent.name}</p>
                {replied ? <div className={`mt-1 border-l-2 pl-2 text-xs ${own ? "border-primary-foreground/50 text-primary-foreground/75" : "border-primary/40 text-muted-foreground"}`}><span className="line-clamp-2">{replied.text}</span></div> : null}
                <p className="mt-1 whitespace-pre-wrap text-sm leading-6">{message.text}</p>
                {message.scenario_results?.length ? <div className="mt-2 grid gap-2 sm:grid-cols-2">{message.scenario_results.map((option) => <div key={option.name} className="rounded-lg border border-border bg-background/70 p-2 text-xs"><b>{option.name}</b><p className="mt-1">Natija: {option.projected_value ?? "—"} · Ishonch: {option.confidence}%</p>{option.projected_interval ? <p className="text-muted-foreground">Oraliq: {option.projected_interval[0]}–{option.projected_interval[1]}</p> : null}</div>)}</div> : null}
                {message.open_questions?.map((question) => <button key={question} type="button" onClick={() => { setReplyTo(message); setText(question); }} className="mt-2 block w-full rounded-lg border border-current/15 px-2 py-1.5 text-left text-xs hover:bg-black/5">↩ {question}</button>)}
                {message.sources?.length ? <div className="mt-2 flex flex-wrap gap-1">{message.sources.slice(0, 4).map((source) => <a key={source.url} href={source.url} target="_blank" rel="noreferrer" className="rounded-full bg-background/70 px-2 py-1 text-[11px] text-primary hover:underline">{source.title || new URL(source.url).hostname}</a>)}</div> : null}
                <div className={`mt-1 flex items-center justify-between gap-3 text-[11px] ${own ? "text-primary-foreground/65" : "text-muted-foreground"}`}><span>{fmtDateTime(message.created_at)}</span>{!own ? <span className="flex gap-2"><button type="button" onClick={() => setReplyTo(message)} className="hover:underline">Reply</button><button type="button" onClick={() => setForwarded(message)} className="hover:underline">Forward</button></span> : null}</div>
              </div>
            </article>
          );
        })}
        {pendingReplyId && !sequentialReplies.length ? (
          <div className="flex items-end gap-2">
            <span className="flex h-9 w-9 items-center justify-center rounded-full bg-primary text-xs font-bold text-primary-foreground">AI</span>
            <div className="rounded-2xl rounded-bl-sm border border-border bg-card px-3 py-2 text-sm text-muted-foreground shadow-sm">
              Kengash savolni tahlil qilmoqda<span className="animate-pulse">…</span>
            </div>
          </div>
        ) : null}
      </div>

      {forwarded ? <div className="border-t border-border bg-muted/40 p-3"><div className="flex flex-col gap-2 sm:flex-row"><div className="min-w-0 flex-1 rounded-lg border-l-4 border-primary bg-background px-3 py-2 text-xs"><b>Tasdiqlanadigan amal — Forward:</b> <span className="line-clamp-1">{forwarded.text}</span></div><RecipientPicker value={recipient} onChange={setRecipient} disabled={forward.isPending}/><Button loading={forward.isPending} disabled={!recipient} onClick={() => forward.mutate()}>Aniq shu xodimga yuborish</Button><Button variant="ghost" onClick={() => setForwarded(null)}>Bekor qilish</Button></div></div> : null}

      {scenarioOpen ? <div className="border-t border-border bg-muted/40 p-3"><div className="mx-auto max-w-3xl space-y-3"><div><b className="text-sm">Qaror laboratoriyasi</b><p className="text-xs text-muted-foreground">Joriy ko‘rsatkich va ikki variantning taxminiy o‘zgarishini kiriting. “Hech narsa qilmaslik” avtomatik qo‘shiladi.</p></div><Input type="number" value={baseline} onChange={(event) => setBaseline(event.target.value)} placeholder="Joriy ko‘rsatkich" />{scenarioOptions.map((option, index) => <div key={index} className="grid gap-2 sm:grid-cols-[1fr_130px_130px]"><Input value={option.name} onChange={(event) => setScenarioOptions((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, name: event.target.value } : item))} placeholder={`${index + 1}-variant nomi`} /><Input type="number" value={option.expected_delta} onChange={(event) => setScenarioOptions((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, expected_delta: event.target.value } : item))} placeholder="Kutilgan o‘zgarish"/><Input type="number" min="0" max="100" value={option.confidence} onChange={(event) => setScenarioOptions((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, confidence: event.target.value } : item))} placeholder="Ishonch %"/></div>)}<div className="flex gap-2"><Button loading={compare.isPending} disabled={scenarioOptions.some((option) => !option.name.trim())} onClick={() => compare.mutate()}>Hisoblash va chatga saqlash</Button><Button variant="ghost" onClick={() => setScenarioOpen(false)}>Bekor qilish</Button></div></div></div> : null}

      <div className="border-t border-border bg-card p-3">
        <div>
          {replyTo ? <div className="mb-2 flex items-start justify-between rounded-lg border-l-4 border-primary bg-muted/50 px-3 py-2 text-xs"><div><b>{AGENTS.find((agent) => agent.key === replyTo.sender_key)?.name || "Xabar"}ga reply</b><p className="line-clamp-1 text-muted-foreground">{replyTo.text}</p></div><button type="button" onClick={() => setReplyTo(null)} aria-label="Replyni bekor qilish">×</button></div> : null}
          <div className="flex items-end gap-2 rounded-2xl border border-border bg-muted/35 p-2">
            <label className="flex h-9 w-9 shrink-0 cursor-pointer items-center justify-center rounded-full hover:bg-muted" title="Fayl biriktirish"><MSIcon name="attach_file" className="h-5 w-5"/><input type="file" className="sr-only" onChange={(event) => setFile(event.target.files?.[0] ?? null)}/></label>
            <Textarea value={text} onChange={(event) => setText(event.target.value)} rows={2} className="min-h-10 resize-none border-0 bg-transparent shadow-none" placeholder="Agentlarga yozing yoki xabarga reply qiling…" />
            <VoiceComposer onTranscript={setText}/>
            <Button size="icon" loading={send.isPending} disabled={!text.trim() && !file} onClick={() => send.mutate()} aria-label="Xabar yuborish"><MSIcon name="send" className="h-4 w-4"/></Button>
          </div>
          {file ? <p className="mt-1 text-xs text-primary"><MSIcon name="description" className="mr-1 inline h-3.5 w-3.5"/>{file.name}</p> : null}
          {items.length ? <div className="mt-2 flex flex-wrap gap-x-4 gap-y-2 text-xs text-primary">
            <button type="button" className="hover:underline" onClick={() => setScenarioOpen(true)}>Variantlarni solishtirish</button>
            <button type="button" className="hover:underline" onClick={() => setText("Tanlangan yo‘lni amalga oshirish uchun mas’ul, muddat, nazorat mezoni va birinchi qadamdan iborat aniq amal rejasini tuzing.")}>Amal rejasini tuzish</button>
            <button type="button" className="hover:underline" onClick={() => setText("Boshqa ma’lumot yo‘q, bori shu. Mavjud ma’lumot va ochiq taxminlar asosida aniq xulosa va keyingi qadamni bering.")}>Boshqa ma’lumot yo‘q — bori shu</button>
          </div> : null}
          {error ? <p role="alert" className="mt-2 text-xs text-destructive">{error}</p> : null}
        </div>
      </div>
    </section>
  );
}

function EvidencePanel({
  caseId,
  evidence,
  claims,
  onUpdate,
}: {
  caseId: string;
  evidence: CommandEvidence[];
  claims: CommandClaim[];
  onUpdate: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [label, setLabel] = useState("");
  const [url, setUrl] = useState("");
  const [excerpt, setExcerpt] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const add = useMutation({
    mutationFn: () =>
      aiCommandCenterApi.addEvidence(caseId, {
        kind: "external",
        ref_type: "manual_link",
        ref_id: idKey(),
        label: label.trim(),
        source_url: url.trim() || undefined,
        excerpt: excerpt.trim() || undefined,
      }),
    onSuccess: () => {
      setLabel("");
      setUrl("");
      setExcerpt("");
      setErr(null);
      onUpdate();
    },
    onError: (error) => setErr(errorText(error)),
  });

  return (
    <>
      <Button
        size="sm"
        variant="outline"
        onClick={() => setOpen(true)}
        className="border-primary/40 bg-primary/10 text-primary"
      >
        <MSIcon name="account_tree" className="mr-1 h-4 w-4" />
        Dalillar {evidence.length}
      </Button>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[90dvh] max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Dalil grafigi</DialogTitle>
          <DialogDescription>
            Tizim dalillari va siz qo‘shgan dalillar bitta xaritada ko‘rsatiladi.
          </DialogDescription>
        </DialogHeader>

          <div className="rounded-lg border border-primary/20 bg-primary/5 p-3">
            <p className="text-sm font-semibold">Yangi dalilni qo‘shish</p>
            <div className="mt-2 grid gap-2">
              <Input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Dalil nomi" />
              <Input
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://… yoki ichki havola"
              />
              <Textarea
                value={excerpt}
                onChange={(e) => setExcerpt(e.target.value)}
                placeholder="Dalil nimani isbotlaydi?"
                rows={2}
              />
              <Button
                size="sm"
                variant="outline"
                loading={add.isPending}
                disabled={label.trim().length < 2}
                onClick={() => add.mutate()}
                className="border-primary/40 bg-primary/10 text-primary"
              >
                Dalilni ulash
              </Button>
              {err ? <p role="alert" className="text-sm text-destructive">{err}</p> : null}
            </div>
          </div>

          <div className="space-y-3">
            {evidence.length ? (
              evidence.map((item) => (
                <div
                  key={item.id}
                  className={`rounded-xl border p-3 ${
                    item.is_stale ? "border-amber-300/50 bg-amber-300/10" : "border-border bg-muted/60"
                  }`}
                >
                  <div className="flex items-start gap-2">
                    <MSIcon
                      name={
                        item.kind === "task"
                          ? "assignment"
                          : item.kind === "file"
                            ? "description"
                            : "link"
                      }
                      className="mt-0.5 h-4 w-4 text-primary"
                    />
                    <div className="min-w-0 flex-1">
                        <p className="font-medium text-foreground">
                          {item.source_url ? (
                            <a
                            href={item.source_url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-primary hover:underline"
                          >
                            {item.label}
                            <MSIcon
                              name="open_in_new"
                              className="ml-1 inline h-3.5 w-3.5"
                            />
                          </a>
                        ) : (
                          item.label
                          )}
                        </p>
                      <p className="text-xs text-muted-foreground">
                        {item.ref_type} · {item.ref_id}
                        {item.is_stale ? " · Manba yangilanmoqda" : ""}
                      </p>
                      {item.excerpt ? (
                        <p className="mt-2 line-clamp-4 text-sm">{item.excerpt}</p>
                      ) : null}
                    </div>
                  </div>
                </div>
              ))
            ) : (
              <p className="py-6 text-center text-sm text-muted-foreground">
                Hali dalil biriktirilmagan. Kengash dalillarning yetishmasligi shiftda ko‘rsatib boriladi.
              </p>
            )}
          </div>

          <div className="border-t pt-3">
            <p className="text-sm font-semibold text-foreground">Da’volar</p>
            {claims.map((claim) => (
              <div
                key={claim.id}
                className={`mt-2 rounded-xl border-l-4 p-2 text-sm ${
                  claim.type === "supported"
                    ? "border-emerald-400/80 bg-emerald-500/10"
                    : claim.type === "contested"
                      ? "border-red-400/80 bg-red-500/10"
                      : "border-amber-400/80 bg-amber-500/10"
                }`}
              >
                <span className="font-medium text-foreground">{claim.statement}</span>
                <span className="ml-2 text-xs text-muted-foreground">
                  {humanClaimType(claim.type)} · {claim.confidence}% · {claim.evidence_ids.length} ta dalil
                </span>
              </div>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}

function ScenarioPanel({ caseId }: { caseId: string }) {
  const [results, setResults] = useState<ScenarioOption[]>([]);
  const compare = useMutation({
    mutationFn: () =>
      aiCommandCenterApi.compareScenarios(caseId, {
        baseline: 50,
        options: [
          {
            name: "Nazoratni kuchaytirish",
            expected_delta: 12,
            confidence: 68,
            assumptions: ["Mas’ullar javob beradi"],
          },
          {
            name: "Yuklamani qayta taqsimlash",
            expected_delta: 18,
            confidence: 74,
            assumptions: ["Vakolat mavjud"],
          },
        ],
        workload: {},
        dependencies: [],
      }),
    onSuccess: (response) => {
      setResults(normalizeScenarios(response.data as ScenarioCompareResponse));
    },
  });

  return (
    <section className="overflow-hidden rounded-2xl border border-border bg-card p-4">
      <div className="flex items-start justify-between gap-2 rounded-2xl bg-muted/60 p-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-muted-foreground">
            Qaror laboratoriyasi
          </p>
          <h2 className="mt-1 text-lg font-bold">Variantlarni baholash</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Bu faqat taxminiy simulyatsiya; natija ishonchi alohida ko‘rsatiladi.
          </p>
        </div>
        <Button
          size="sm"
          variant="outline"
          loading={compare.isPending}
          onClick={() => compare.mutate()}
          className="border-primary/40 bg-primary/10 text-primary"
        >
          Variantlarni hisoblash
        </Button>
      </div>

      <div className="mt-4 grid gap-3 md:grid-cols-3">
        {results.length ? (
          results.map((item) => (
            <div key={item.name} className="rounded-xl border border-border bg-muted/60 p-3">
              <p className="font-semibold text-sm">{item.name}</p>
              <p className="mt-2 text-2xl font-bold text-primary">
                {item.projected_value ?? "—"}
              </p>
              <p className="text-xs text-muted-foreground">
                Natija: {item.adjusted_confidence ?? item.confidence}% ishonch
              </p>
              {item.projected_interval ? (
                <p className="mt-1 text-xs text-muted-foreground">
                  Noaniqlik oralig‘i: {item.projected_interval[0]}–{item.projected_interval[1]}
                </p>
              ) : null}
              <p className="mt-2 text-xs text-muted-foreground">
                Taxminlar: {(item.assumptions_required ?? item.assumptions ?? []).join("; ") || "kiritilmagan"}
              </p>
            </div>
          ))
        ) : (
          <p className="col-span-full rounded-xl border border-dashed p-4 text-sm text-muted-foreground">
            Variantlarni hisoblash tugmasini bosing — “hech qanday o‘zgartirish” varianti ham ko‘rinadi.
          </p>
        )}
      </div>
    </section>
  );
}

function ActionAndMission({ caseId }: { caseId: string }) {
  const qc = useQueryClient();
  const [recipient, setRecipient] = useState("");
  const [message, setMessage] = useState("");
  const [proposal, setProposal] = useState<ActionProposal | null>(null);
  const [mission, setMission] = useState<Mission | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const recipients = useQuery({
    queryKey: ["ai-command-recipient-users"],
    queryFn: () => usersApi.list({ is_active: true }).then((response) => response.data as User[]),
    staleTime: 60_000,
  });

  const recipientName = recipients.data?.find((user) => user.id === proposalRecipientId(proposal, recipient))?.full_name;

  const propose = useMutation({
    mutationFn: () =>
      aiCommandCenterApi.proposeAction(caseId, {
        action_type: "send_message",
        payload: { recipient_id: recipient, text: message },
        idempotency_key: idKey(),
      }),
    onSuccess: (res) => setProposal(res.data as ActionProposal),
    onError: (error) => setErr(errorText(error)),
  });

  const confirm = useMutation({
    mutationFn: () => aiCommandCenterApi.confirmAction(proposal!),
    onSuccess: (res) => {
      setProposal(res.data as ActionProposal);
      qc.invalidateQueries({ queryKey: ["ai-cases"] });
    },
    onError: (error) => setErr(errorText(error)),
  });

  const createMission = useMutation({
    mutationFn: () =>
      aiCommandCenterApi.createMission(caseId, {
        objective: "Kechikish xavfini kamaytirish",
        metric_key: "overdue_tasks",
        baseline: 50,
        target: 30,
      }),
    onSuccess: async (res) => {
      const item = await aiCommandCenterApi.mission(res.data.id);
      setMission(item.data as Mission);
    },
  });

  const terminal = proposal && ["succeeded", "failed", "rejected", "expired"].includes(proposal.status);
  const proposalPayload = (proposal?.payload ?? {}) as ActionPayload;
  const proposalText = proposalPayload.text || "—";
  const proposalRecipient = proposalPayload.recipient_id || "";
  const status = proposal?.status ? proposalStatusLabel[proposal.status] ?? proposal.status : "";

  return (
    <section className="overflow-hidden rounded-2xl border border-border bg-card p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-primary">
            Tasdiqlanadigan amal
          </p>
          <h2 className="mt-1 text-lg font-bold">Tasdiqlash oqimi</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            AI faqat taklif qiladi; tasdiqlashdan keyin amaliy ijro yozib olinadi.
          </p>
        </div>
        <Button size="sm" variant="outline" loading={createMission.isPending} onClick={() => createMission.mutate()}>
          Reja ochish
        </Button>
      </div>

      <div className="mt-3 grid gap-2 md:grid-cols-2">
          <RecipientPicker
            value={recipient}
            onChange={setRecipient}
          />
          <div className="rounded-xl border border-border bg-muted/60 p-2">
            <Textarea
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Xabar matni"
              rows={5}
              className="border-0 bg-transparent"
            />
          </div>
      </div>

      <div className="mt-2 flex flex-wrap gap-2">
          <Button
            size="sm"
            variant="outline"
            loading={propose.isPending}
            disabled={!recipient.trim() || !message.trim()}
            onClick={() => propose.mutate()}
            className="border-primary/40 bg-primary/10 text-primary"
          >
            Taklifni ko‘rish
          </Button>
      </div>

      {proposal ? (
        <div className="mt-4 rounded-xl border border-amber-300/50 bg-amber-300/10 p-3">
        <p className="font-semibold">Amal ko‘rinishi</p>
          <p className="mt-1 text-sm">
            Qabul qiluvchi: <b>{recipientName || "Aniq xodim tanlanmagan"}</b>
          </p>
          <p className="text-sm">Xabar: {proposalText}</p>
          <p className="mt-2 text-xs text-muted-foreground">
            Holat: {status}
          </p>
          {proposal.dry_run.missing_fields?.length ? (
            <p className="mt-2 text-sm text-destructive">
              Yetishmayotgan maydonlar: {proposal.dry_run.missing_fields.join(", ")}
            </p>
          ) : null}
          <Button
            className="mt-3 border-primary/30 bg-primary/10 text-primary"
            size="sm"
            loading={confirm.isPending}
            disabled={!proposal.dry_run.safe_to_confirm || !!terminal}
            onClick={() => confirm.mutate()}
          >
            Tasdiqlash — amalni bajarish
          </Button>
          {proposal.receipt ? (
            <p className={`mt-2 text-xs ${proposal.status === "succeeded" ? "text-emerald-700" : "text-destructive"}`}>
              {proposal.status === "succeeded"
                ? "Ijro cheki qayd etildi va amal bajarildi."
                : "Amal bajarilmadi; xato cheki auditga yozildi."}
            </p>
          ) : null}
        </div>
      ) : null}

      {mission ? (
        <div className="mt-4 rounded-xl border border-emerald-200/50 bg-emerald-300/10 p-3">
          <p className="font-semibold">Reja: {mission.objective}</p>
          <div className="mt-2 flex items-end gap-4">
            <div>
              <p className="text-xs text-muted-foreground">Asosiy ko‘rsatkich</p>
              <p className="text-xl font-bold">{mission.baseline}</p>
            </div>
            <MSIcon name="trending_flat" className="mb-1 h-5 w-5 text-emerald-700" />
            <div>
              <p className="text-xs text-muted-foreground">Maqsad</p>
              <p className="text-xl font-bold text-emerald-700">{mission.target}</p>
            </div>
            <span className="text-xs text-muted-foreground">{mission.status}</span>
          </div>
        </div>
      ) : null}

      {err ? <p role="alert" className="mt-3 text-sm text-destructive">{err}</p> : null}
    </section>
  );
}

const proposalRecipientId = (proposal: ActionProposal | null, fallback: string) => {
  const payload = (proposal?.payload ?? {}) as ActionPayload;
  return typeof payload.recipient_id === "string" ? payload.recipient_id : fallback;
};

function CaseTimeline({
  caseId,
  detailStatus,
}: {
  caseId: string;
  detailStatus?: string;
}) {
  const timeline = useQuery({
    queryKey: ["ai-timeline", caseId],
    queryFn: () =>
      aiCommandCenterApi.timeline(caseId).then((r) => r.data as CommandTimelineEvent[]),
  });

  const timelineItems = useMemo(() => timeline.data ?? [], [timeline.data]);

  return (
      <section className="rounded-2xl border bg-card p-4">
      <h2 className="font-semibold">Boshqaruv vaqt o‘qi</h2>
      <div className="mt-3 space-y-3">
        {timelineItems.length ? (
          timelineItems.map((event) => (
            <div key={event.id} className="border-l-2 border-primary/30 pl-3">
              <p className="text-sm font-medium">
                {humanTimelineLabel(event.type)} · {detailStatus ?? "holat"}
              </p>
              {event.rationale ? <p className="text-sm text-muted-foreground">{event.rationale}</p> : null}
              <p className="mt-1 text-xs text-muted-foreground">{fmtDateTime(event.created_at)}</p>
            </div>
          ))
        ) : (
          <p className="text-sm text-muted-foreground">
            Savol, dalil, Kengash va tasdiqlangan amallar shu uzluksiz vaqt oqimida paydo bo‘ladi.
          </p>
        )}
      </div>
    </section>
  );
}

function CaseManageActions({ caseItem, onUpdate, onDeleted }: { caseItem: DecisionCase; onUpdate: () => void; onDeleted: () => void }) {
  const me = useAuthStore((state) => state.user);
  const canManage = Boolean(me && (me.role === "super_admin" || me.id === caseItem.owner_id));
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState(caseItem.title);
  const [question, setQuestion] = useState(caseItem.question);
  const [error, setError] = useState<string | null>(null);
  const edit = useMutation({
    mutationFn: () => aiCommandCenterApi.updateCase(caseItem.id, { title: title.trim(), question: question.trim() }),
    onSuccess: () => { setOpen(false); onUpdate(); },
    onError: (e) => setError(errorText(e)),
  });
  const remove = useMutation({
    mutationFn: () => aiCommandCenterApi.deleteCase(caseItem.id),
    onSuccess: onDeleted,
    onError: (e) => setError(errorText(e)),
  });
  if (!canManage) return null;
  return (
    <>
      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
          <MSIcon name="edit" className="mr-1 h-4 w-4" /> Tahrirlash
        </Button>
        <Button size="sm" variant="outline" className="text-destructive hover:text-destructive" loading={remove.isPending} onClick={() => {
          if (window.confirm("Bu AI ishini o‘chirishni tasdiqlaysizmi?")) remove.mutate();
        }}>
          <MSIcon name="delete" className="mr-1 h-4 w-4" /> O‘chirish
        </Button>
      </div>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl border-border bg-card">
          <DialogHeader>
            <DialogTitle>AI ishini tahrirlash</DialogTitle>
            <DialogDescription>Savol va sarlavha yangilanadi, mavjud dalillar saqlanib qoladi.</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <Input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="Sarlavha" />
            <Textarea value={question} onChange={(event) => setQuestion(event.target.value)} rows={5} placeholder="Asosiy savol" />
          </div>
          {error ? <p role="alert" className="text-sm text-destructive">{error}</p> : null}
          <DialogFooter>
            <Button variant="outline" onClick={() => setOpen(false)}>Bekor qilish</Button>
            <Button loading={edit.isPending} disabled={title.trim().length < 3 || question.trim().length < 3} onClick={() => edit.mutate()}>Saqlash</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

export function AiCommandCenterWorkspace() {
  const [selectedId, setSelectedId] = useState<string>();
  const [newOpen, setNewOpen] = useState(false);

  const cases = useQuery({
    queryKey: ["ai-cases"],
    queryFn: () => aiCommandCenterApi.cases().then((r) => r.data as DecisionCase[]),
  });

  useEffect(() => {
    if (!selectedId && cases.data?.[0]) {
      setSelectedId(cases.data[0].id);
    }
  }, [cases.data, selectedId]);

  const detail = useQuery({
    queryKey: ["ai-case", selectedId],
    queryFn: () => aiCommandCenterApi.case(selectedId!).then((r) => r.data as DecisionCase),
    enabled: !!selectedId,
  });
  const evidence = useQuery({
    queryKey: ["ai-evidence", selectedId],
    queryFn: () => aiCommandCenterApi.evidence(selectedId!).then((r) => r.data as CommandEvidence[]),
    enabled: !!selectedId,
  });
  const claims = useQuery({
    queryKey: ["ai-claims", selectedId],
    queryFn: () => aiCommandCenterApi.claims(selectedId!).then((r) => r.data as CommandClaim[]),
    enabled: !!selectedId,
  });

  const refresh = () => {
    detail.refetch();
    claims.refetch();
    evidence.refetch();
    cases.refetch();
  };

  return (
    <div className="grid h-[calc(100dvh-3.5rem)] min-h-0 grid-rows-[auto_minmax(0,1fr)] overflow-hidden bg-background md:grid-cols-[300px_minmax(0,1fr)] md:grid-rows-1">
      <CaseRail
        cases={cases.data ?? []}
        selectedId={selectedId}
        onSelect={setSelectedId}
        onNew={() => setNewOpen(true)}
      />

      <main className="min-h-0 min-w-0 overflow-y-auto overscroll-contain p-3 sm:p-5">
        {cases.isLoading ? (
          <div className="space-y-4">
            <Skeleton className="h-20 w-full" />
            <Skeleton className="h-60 w-full" />
          </div>
        ) : !selectedId ? (
          <div className="flex min-h-80 flex-col items-center justify-center rounded-2xl border border-dashed p-8 text-center">
            <MSIcon name="account_tree" className="h-10 w-10 text-primary" />
            <h1 className="mt-3 text-xl font-bold">Birinchi AI ishingizni boshlang</h1>
            <p className="mt-1 max-w-lg text-sm text-muted-foreground">
              Rahbar savolini kiriting — dalillar, Kengash, variant va tasdiqlangan amal bitta oqimda.
            </p>
            <Button className="mt-4" onClick={() => setNewOpen(true)}>
              Yangi AI ishi
            </Button>
          </div>
        ) : detail.isLoading ? (
          <Skeleton className="h-96 w-full" />
        ) : detail.isError || !detail.data ? (
          <p role="alert" className="rounded-lg border border-destructive/30 p-5 text-destructive">
            Ishni ochib bo‘lmadi yoki sizda ruxsat yo‘q.
          </p>
        ) : (
          <div className="mx-auto max-w-7xl space-y-4">
            <header className="rounded-2xl border border-border bg-card p-4 shadow-sm sm:p-5">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-semibold uppercase tracking-[0.2em] text-muted-foreground">
                    AI ish holati · {CASE_STATUS_LABELS[detail.data.status] ?? detail.data.status}
                  </p>
                  <h1 className="mt-1 break-words text-2xl font-bold">{detail.data.title}</h1>
                  <p className="mt-2 break-words text-sm leading-6 text-muted-foreground">{detail.data.question}</p>
                </div>
                <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto sm:justify-end">
                  <span className="rounded-full bg-primary/10 px-2 py-1 text-xs text-primary">
                    Dalil ishonchi: {detail.data.confidence}%
                  </span>
                  <EvidencePanel
                    caseId={selectedId}
                    evidence={evidence.data ?? []}
                    claims={claims.data ?? []}
                    onUpdate={refresh}
                  />
                  <CaseManageActions
                    caseItem={detail.data}
                    onUpdate={refresh}
                    onDeleted={() => { setSelectedId(undefined); cases.refetch(); }}
                  />
                </div>
              </div>
            </header>

            <AgentRoster />
            <CouncilChatPanel key={selectedId} caseId={selectedId} onUpdate={refresh} />
          </div>
        )}

        <NewCaseDialog
          open={newOpen}
          onOpenChange={setNewOpen}
          onCreated={setSelectedId}
        />
      </main>
    </div>
  );
}
