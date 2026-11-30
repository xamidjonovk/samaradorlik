export type Role = "super_admin" | "rahbar" | "bolim_boshlighi" | "reviewer" | "xodim" | "kuzatuvchi";

// projects-o9i1: admin-configurable assignment-flow rule.
export interface TaskFlowRule {
  id: string;
  name: string;
  scope_role?: Role | null;
  scope_department_id?: string | null;
  min_level: number;
  max_level: number;
  allow_cross_dept: boolean;
  allow_assign_creator: boolean;
  enabled: boolean;
  priority: number;
  created_at: string;
  updated_at: string;
}

export type TaskType = "simple" | "linked" | "recurring" | "urgent" | "team";
export type TaskPriority = "high" | "medium" | "low";

// TASK_FLOW.md §2.1: canonical global Task statuses (+ §11 LOCKED dependency gate).
// "blocked" is per-executor only and "delayed/escalated" are flags — never set on Task.status.
export type TaskStatus =
  | "created"
  | "locked"
  | "assigned"
  | "in_progress"
  | "in_review"
  | "completed"
  | "cancelled"
  | "archived"
  // Per-executor only (TaskAssignee.status). Listed here so the type covers
  // both Task.status and TaskAssignee.status without a second alias.
  | "blocked";

// TASK_FLOW.md §2.2: non-blocking sub-state flags. Combine with TaskStatus.
// at_risk_unstarted is raised by the estimate watchdog (samaradorlik-hpj) when
// the time left no longer covers the executor's own effort estimate.
export type TaskFlagType =
  | "delayed"
  | "blocked"
  | "escalated"
  | "irrelevant_response"
  | "at_risk_unstarted";

// samaradorlik-hpj: effort-estimate buckets the review wizard offers. These
// literals ARE the wire values (the backend enum stores the labels), so never
// derive them from a localized display string.
export type EffortRange =
  | "<1h"
  | "1-4h"
  | "1 day"
  | "2-3 days"
  | "4-7 days"
  | ">1 week";

export type TaskApprovalDecision = "pending" | "approved" | "rejected" | "stale";

export type ExecutorRemovalRequestStatus =
  | "pending"
  | "approved"
  | "rejected"
  | "cancelled";

export type BlockerType = "technical" | "missing_info" | "waiting_dept" | "resource" | "other";
export type BlockerStatus = "open" | "acknowledged" | "resolved";

export interface User {
  id: string;
  username: string;
  email: string;
  phone?: string;
  full_name: string;
  role: Role;
  department_id?: string;
  score: number;
  level?: number;
  is_active?: boolean;
  deleted_at?: string | null;
  can_send_manual_fcm?: boolean;
  totp_enabled?: boolean;
  must_change_password?: boolean;
  // TASK_FLOW.md §10: repeat-offender assignment lock.
  assignment_locked?: boolean;
  locked_at?: string | null;
  locked_reason?: string | null;
  created_at?: string;
  last_login_at?: string | null;
  // null/undefined — xodim hali dastlabki (hammaga bir xil berilgan) parolni
  // o'zgartirmagan. /link-telegram sahifasidagi «parolni o'zgartiring»
  // formasi shu maydonga qarab chiqadi.
  password_changed_at?: string | null;
  // Self-service profile fields (editable by the user via /profile).
  avatar_url?: string | null;
  birth_date?: string | null; // ISO date (YYYY-MM-DD)
  age?: number | null; // derived server-side from birth_date
  gender?: Gender | null;
  telegram?: string | null;
  address_district_id?: string | null;
  address_line?: string | null;
  // Role descriptions — what this person is responsible for. Fed to the AI
  // executor-selection paths. `role_description` is admin-owned (read-only for
  // the user); `role_description_self` is user-owned and admin-editable.
  role_description?: string | null;
  role_description_self?: string | null;
  // Optional default origin preselected whenever this user creates a task.
  default_task_source_id?: string | null;
  // Lavozim nomi — admin-set job position, display only. Deliberately NOT part
  // of any AI prompt or matching query, unlike the role descriptions above.
  job_title?: string | null;
  // Whether the account is bound to a Telegram account (derived server-side
  // from users.telegram_user_id). Distinct from `telegram` above, which is
  // free-text contact info and says nothing about linking. Used only to gate
  // first-login navigation to /link-telegram; GET /telegram/link/status stays
  // the source of truth for the link screen's own polling.
  telegram_linked?: boolean;
  // Non-null only while the current session is an impersonation (super_admin
  // acting as this user). Returned by /users/me and by the login/refresh
  // token response; drives the impersonation banner and the terminate control.
  impersonator?: Impersonator | null;
}

/** The real super_admin behind an impersonated session. */
export interface Impersonator {
  id: string;
  username: string;
  full_name: string;
}

export type Gender = "male" | "female";

// ── Muammoli vaziyatlar / adaptive 5 Whys ──────────────────────────────────
// These wire types deliberately keep facts, AI interpretation and pending
// information distinct. The UI must never turn an unfinished interview into a
// leader-ready conclusion.
export type ProblemSeverity = "low" | "medium" | "high" | "critical";
export type ProblemConfidentiality = "normal" | "restricted";
export type ProblemStatus =
  | "draft" | "intake" | "interviewing_reporter" | "collecting_responses"
  | "analyzing" | "needs_more_info" | "root_cause_ready" | "reporter_review"
  | "ready_to_send" | "ready_to_send_with_pending" | "incomplete_escalated"
  | "sent_to_leader" | "leader_reviewing" | "escalated_to_next_leader"
  | "council_case_created" | "actioned" | "resolved" | "closed"
  | "critical_early_alert" | "paused_by_reporter" | "awaiting_leader_selection"
  | "awaiting_recipient_selection"
  | "cancelled" | "restricted_review";
export type RootCauseConfidence = "supported" | "contested" | "hypothesis";
export type InformationRequestStatus = "pending" | "answered" | "declined" | "overdue" | "extension_requested" | "closed";

export interface ProblemPerson {
  id: string;
  full_name: string;
  avatar_url?: string | null;
  job_title?: string | null;
  department_name?: string | null;
}

export interface ProblemFile {
  id: string;
  filename: string;
  size_bytes?: number;
  content_type?: string | null;
  created_at?: string;
  url?: string | null;
}

export interface ProblemWhyStep {
  id: string;
  level: number;
  question: string;
  question_goal?: string | null;
  answer?: string | null;
  answer_author?: ProblemPerson | null;
  answered_at?: string | null;
  evidence_ids?: string[];
  status?: "pending" | "answered" | "confirmed";
}

export interface ProblemInformationRequest {
  id: string;
  recipient: ProblemPerson;
  question: string;
  reason?: string | null;
  due_at?: string | null;
  created_at?: string;
  status: InformationRequestStatus;
  delivery_status?: string | null;
  reminder_count?: number;
  answer?: string | null;
  files?: ProblemFile[];
  problem_version?: number;
}

export interface ProblemInformationRequestSuggestion {
  recipient: ProblemPerson;
  selection_basis: string;
  proposed_question: string;
  rank: number;
  requires_reporter_confirmation: true;
}

export interface ProblemRootCause {
  text: string;
  classification?: string | null;
  confidence: RootCauseConfidence;
  evidence_count?: number;
  missing_information?: string[];
  corrective_actions?: string[];
}

export interface ProblemRoute {
  id: string;
  sequence_no: number;
  from_leader?: ProblemPerson | null;
  to_leader: ProblemPerson;
  summary?: string | null;
  created_at: string;
  status?: "active" | "superseded" | "resolved";
}

export interface ProblemMessage {
  id: string;
  content: string;
  author: ProblemPerson;
  created_at: string;
  read_at?: string | null;
  files?: ProblemFile[];
}

export interface ProblemTimelineEvent {
  id: string;
  type: string;
  title: string;
  description?: string | null;
  created_at: string;
  actor?: ProblemPerson | null;
}

export interface ProblemCase {
  id: string;
  title: string;
  description: string;
  status: ProblemStatus;
  severity: ProblemSeverity;
  confidentiality: ProblemConfidentiality;
  reporter: ProblemPerson;
  linked_task_id?: string | null;
  linked_response_id?: string | null;
  occurred_at?: string | null;
  location?: string | null;
  impact?: string | null;
  created_at: string;
  updated_at?: string;
  version?: number;
  executive_summary?: string | null;
  root_cause?: ProblemRootCause | null;
  why_steps?: ProblemWhyStep[];
  files?: ProblemFile[];
  pending_requests?: ProblemInformationRequest[];
  routes?: ProblemRoute[];
  unread_messages?: number;
  current_leader?: ProblemPerson | null;
  selected_leader_id?: string | null;
}

export interface ProblemListResponse { items: ProblemCase[]; next_cursor?: string | null; total?: number; }

export interface EligibleProblemLeader extends ProblemPerson {
  relationship_label?: string | null;
  is_default: boolean;
  can_receive: boolean;
}

// ── AI Hokimlik / Command Center ────────────────────────────────────────────
export type DecisionCaseStatus = "intake" | "council_review" | "awaiting_approval" | "mission_active" | "closed" | string;
export interface DecisionCase { id: string; owner_id: string; title: string; question: string; status: DecisionCaseStatus; sensitivity: "internal" | "restricted" | "confidential"; evidence_version: number; summary?: string | null; confidence: number; created_at: string; }
export interface CommandEvidence { id: string; kind: "task" | "file" | "message" | "problem" | "external" | string; label: string; ref_type: string; ref_id: string; excerpt?: string | null; source_url?: string | null; snapshot_locator?: Record<string, unknown>; is_stale?: boolean; stale_at?: string | null; }
export interface CommandClaim { id: string; statement: string; type: "supported" | "hypothesis" | "contested" | string; confidence: number; evidence_ids: string[]; contested_by?: string | null; }
export interface CouncilFinding { agent: string; statement: string; evidence_ids: string[]; confidence?: number; }
export interface CouncilResult { run_id?: string; provider?: string; findings?: CouncilFinding[]; synthesis?: { statement?: string; open_questions?: string[]; confidence?: number }; [key: string]: unknown; }
export interface CouncilChatMessage { id: string; kind: "user" | "employee" | "agent" | "synthesis" | "scenario" | "forwarded" | "system"; sender_key: string; sender_name?: string | null; text: string; reply_to_id?: string | null; evidence_ids?: string[]; sources?: Array<{ title?: string; url: string }>; open_questions?: string[]; confidence?: number; recipient_name?: string | null; scenario_results?: ScenarioOption[]; created_at: string; }
export interface ScenarioOption { name: string; expected_delta: number; confidence: number; assumptions?: string[]; assumptions_required?: string[]; projected_value?: number; projected_interval?: [number, number]; adjusted_confidence?: number; workload_penalty?: number; dependency_penalty?: number; uncertainty?: number; engine_version?: string; }
export interface ActionProposal { id: string; case_id: string; action_type: "create_task" | "send_message" | "schedule_meeting" | "request_information" | "escalate_case"; payload: Record<string, unknown>; payload_hash: string; version: number; dry_run: { safe_to_confirm?: boolean; missing_fields?: string[]; preview?: string; [key: string]: unknown }; risk_level: string; status: string; idempotency_key: string; receipt?: Record<string, unknown> | null; expires_at?: string | null; }
export interface Mission { id: string; case_id: string; objective: string; metric_key: string; baseline: number; target: number; status: string; replan_state?: Record<string, unknown>; }
export interface MissionSnapshot { id: string; value: number; note?: string | null; captured_at: string; }

// One score delta in the performance-tab timeline (GET /users/me/performance).
export interface ScoreHistoryItem {
  created_at: string; // ISO datetime
  delta: number;
  reason: string;
  score_after: number;
}

// Personal performance + department standing for the profile "Samaradorlik" tab.
export interface LeaderboardEntry {
  id: string;
  full_name: string;
  department_id?: string | null;
  job_title?: string | null;
  avatar_url?: string | null;
  score: number;
  total_tasks: number;
  completed_tasks: number;
  in_progress_tasks: number;
  new_tasks: number;
  overdue_tasks: number;
  last_login_at?: string | null;
}

export interface UserPerformance {
  score: number;
  level: number;
  total_tasks_assigned: number;
  total_tasks_done: number;
  total_tasks_overdue: number;
  total_blockers_created: number;
  completion_pct: number; // 0..100
  // Department comparison — null/0 when the user has no department.
  department_id?: string | null;
  dept_size: number;
  dept_rank?: number | null; // 1 = top scorer
  dept_percentile?: number | null; // 0..100, higher = better
  dept_avg_score: number;
  dept_avg_completion_pct: number;
  score_history: ScoreHistoryItem[];
}

// Fields a user may change about their own profile (PATCH /users/me/profile).
export interface ProfileSelfUpdate {
  full_name?: string;
  phone?: string | null;
  email?: string;
  birth_date?: string | null;
  gender?: Gender | null;
  telegram?: string | null;
  address_district_id?: string | null;
  address_line?: string | null;
  role_description_self?: string | null;
  default_task_source_id?: string | null;
}

export interface Department {
  id: string;
  name: string;
  code?: string;
  parent_id?: string;
  head_id?: string;
  created_at?: string;
  member_count?: number;
}

export interface DepartmentTreeNode extends Department {
  children: DepartmentTreeNode[];
}

// ── AI-analysed Excel reports (dashboard) ──────────────────────────────────
// Charts arrive with their series already aggregated server-side, so the
// frontend renders them without ever seeing the source spreadsheet.
export type DataReportChartType = "bar" | "line" | "area" | "pie";

export interface DataReportChart {
  type: DataReportChartType;
  title: string;
  x_key: string;
  x_label: string;
  series: string[];
  aggregate: string;
  data: Array<Record<string, string | number>>;
}

export interface DataReportColumn {
  name: string;
  type: string;
}

export interface DataReportVersion {
  id: string;
  version_no: number;
  filename: string;
  size_bytes: number;
  sheet_name?: string | null;
  columns: DataReportColumn[];
  row_count: number;
  charts: DataReportChart[];
  insights: string[];
  summary?: string | null;
  ai_error?: string | null;
  uploaded_by: string;
  created_at: string;
}

export interface DataReportVersionRef {
  id: string;
  version_no: number;
  filename: string;
  row_count: number;
  created_at: string;
}

export interface DataReport {
  id: string;
  title: string;
  prompt?: string | null;
  owner_id: string;
  owner_name?: string | null;
  department_id?: string | null;
  created_at: string;
  updated_at: string;
  version_count: number;
  latest?: DataReportVersion | null;
  history: DataReportVersionRef[];
  can_edit: boolean;
}

// "Dashboardga fayllar" — an admin registers a recurring Excel request aimed at
// one employee; the employee answers with a filled sheet the LLM summarises.
export type DashboardPeriod = "daily" | "weekly" | "monthly" | "quarterly";

export interface DashboardDeadlineSchedule {
  use_default: boolean;
  time: string;
  /** Monday=0 ... Sunday=6. */
  weekday: number;
  month_day: number;
  /** Recurring MM-DD dates, one for each quarter. */
  quarterly_dates: [string, string, string, string];
}
export type DashboardSubmissionStatus = "analysed" | "approved";

export interface DashboardItemCategory {
  id: string;
  name: string;
  created_at: string;
}

// ── Hisobot dashboardi ──────────────────────────────────────────────────────
// Excel + promtlardan hosil bo'ladigan raqamli ko'rinish. Ikki qism:
//   spec      — NIMA ko'rsatiladi (qaysi ustun, qanday jamlash). Admin uni
//               topshiriq yaratishda tahrirlab saqlaydi.
//   dashboard — spec + yuklangan fayldan HISOBLANGAN raqamlar. Har yangi fayl
//               yuklanganda qayta hisoblanadi.
// Raqamlar har doim backendda hisoblanadi; front faqat ko'rsatadi.
export type ReportKpiTone = "primary" | "success" | "warning" | "danger" | "info";
// `first`/`last` jamlamaydi: `row_column`/`row_value` bilan birga AYNAN
// bitta qatorning katagini oladi.
export type ReportAggregate =
  | "sum"
  | "avg"
  | "max"
  | "min"
  | "count"
  | "first"
  | "last";

/** `bar` — vertikal ustunli, `hbar` — gorizontal ustunli. */
export type ReportChartType = "bar" | "hbar" | "line" | "area" | "pie";

export interface ReportKpiSpec {
  label: string;
  // Varaq nomi. Bo'sh — faylning asosiy (eng katta) varag'i.
  sheet?: string;
  // `source: "manual"` bo'lganda bo'sh bo'lishi mumkin.
  column: string;
  aggregate: ReportAggregate;
  // "column" — raqam jadvaldan hisoblanadi; "manual" — admin o'zi kiritgan.
  source?: "column" | "manual";
  manual_value?: number | null;
  // Aniq qatorni tanlash: `row_column` ustunida `row_value` turgan qator.
  // `aggregate: "first"` bilan birga — «shu qatordagi shu katak».
  row_column?: string;
  row_value?: string;
  // Qaysi qatorlardan hisoblanadi: 1 dan boshlanadigan, ikki tomoni ham
  // kiradigan oraliq (bo'sh — chegara yo'q). `skip_totals` «Jami»/«Жами»/
  // «... viloyati» kabi yig'indi qatorlarini tashlab ketadi.
  row_from?: number | null;
  row_to?: number | null;
  skip_totals?: boolean;
  unit: string;
  // null/undefined — avtomatik; 0..6 — verguldan keyingi aniq xonalar.
  decimal_places?: number | null;
  value_format?: "auto" | "raw";
  tone: ReportKpiTone;
}

export interface ReportHighlightSpec {
  title: string;
  sheet?: string;
  category_column: string;
  value_column: string;
  aggregate: ReportAggregate;
  direction: "best" | "worst";
  // Blokda nechta qator ko'rsatiladi (2..10).
  limit?: number;
  // Qaysi qatorlardan hisoblanadi: 1 dan boshlanadigan, ikki tomoni ham
  // kiradigan oraliq (bo'sh — chegara yo'q). `skip_totals` «Jami»/«Жами»/
  // «... viloyati» kabi yig'indi qatorlarini tashlab ketadi.
  row_from?: number | null;
  row_to?: number | null;
  skip_totals?: boolean;
  unit: string;
  decimal_places?: number | null;
  value_format?: "auto" | "raw";
}

/** Erkin matnli izoh bloki — admin yozadi, jadvaldan olinmaydi. */
export interface ReportNoteSpec {
  title?: string;
  text: string;
  tone: ReportKpiTone;
  index?: number;
}

export interface ReportChartSpec {
  title: string;
  sheet?: string;
  type: ReportChartType;
  x_column: string;
  y_columns: string[];
  aggregate: ReportAggregate;
  // Qaysi qatorlardan hisoblanadi: 1 dan boshlanadigan, ikki tomoni ham
  // kiradigan oraliq (bo'sh — chegara yo'q). `skip_totals` «Jami»/«Жами»/
  // «... viloyati» kabi yig'indi qatorlarini tashlab ketadi.
  row_from?: number | null;
  row_to?: number | null;
  skip_totals?: boolean;
  unit: string;
  decimal_places?: number | null;
  value_format?: "auto" | "raw";
}

/**
 * «Mini jadval» — nom · reja (prognoz) · amalda · foiz.
 *
 * `ReportHighlightSpec` bitta o'lchovni reytinglaydi; bu blok rejani va faktni
 * bir qatorda ko'rsatib, bajarilish foizini backendda hisoblaydi va AYNAN o'sha
 * foiz bo'yicha tartiblaydi. `direction` rangni ham belgilaydi: best — yashil,
 * worst — qizil.
 */
/** Mini jadvalning bitta Excel yoki `amalda - reja` farq ustuni. */
export interface ReportTableColumnSpec {
  column: string;
  calculation?: "source" | "difference";
  // `difference` uchun: fact_column - plan_column.
  plan_column?: string;
  fact_column?: string;
  // Ko'rinadigan sarlavha. Bo'sh — ustunning Exceldagi o'z nomi.
  label?: string;
  // Shu ustunning o'lchov birligi. Har bir ustun mustaqil formatlanadi.
  unit?: string;
  // null/undefined — avtomatik; 0..6 — shu ustunning kasr xonalari.
  decimal_places?: number | null;
  value_format?: "auto" | "raw";
}

/** Qo'lda qo'shilgan qator — jadvalda yo'q, lekin ko'rsatilishi kerak.
 *  Qiymatni odam kiritadi, AI emas. */
export interface ReportTableRowSpec {
  name: string;
  // {ustun nomi: qiymat}
  values: Record<string, number | string>;
}

export type ReportTableDirection =
  | "best"
  | "worst"
  | "ascending_green"
  | "descending_red";

/** «Mini jadval»: birinchi ustun — qator nomi, qolganlari Excel ustunlari
 *  yoki ixtiyoriy hisoblangan `amalda - reja` farqi. */
export interface ReportTableSpec {
  title: string;
  sheet?: string;
  // Ustunlar, ko'rinadigan tartibda. Birinchisi — nomlar ustuni.
  columns: ReportTableColumnSpec[];
  // Qaysi ustun bo'yicha tartiblanadi. Bo'sh — jadvaldagi tartib saqlanadi.
  sort_by?: string;
  // Barcha shartlar AND bilan birlashadi. Masalan: Foiz > 100.
  filters?: ReportTableFilterSpec[];
  // Faqat shu Exceldagi qatorlar ko'rinadi (bir nechta qiymat OR bilan).
  include_rows?: string[];
  // Jadvaldan chiqarib tashlanadigan qatorlar (nomi bo'yicha).
  exclude_rows?: string[];
  // Qatorning KO'RINADIGAN nomi: {Exceldagi nom: yangi nom}. Qiymatlar
  // o'zgarmaydi — faqat yozuv.
  row_labels?: Record<string, string>;
  // Qo'lda qo'shilgan qatorlar — qiymatlarni odam kiritadi, AI emas.
  extra_rows?: ReportTableRowSpec[];
  aggregate: ReportAggregate;
  direction: ReportTableDirection;
  // Jadvalda nechta qator ko'rinadi (2..20).
  limit?: number;
  row_from?: number | null;
  row_to?: number | null;
  skip_totals?: boolean;
  // Qator bosilganda, parent_column orqali shu qatorga bog'langan Excel
  // qatorlari ochiladi. Bo'sh bo'lsa jadval oddiyligicha qoladi.
  drilldown?: ReportTableDrilldownSpec | null;
  // Eski saqlangan ta'riflar bilan moslik; yangi kod `columns[].unit` ishlatadi.
  unit?: string;
}

export interface ReportTableDrilldownSpec {
  title: string;
  mode?: "rows" | "column_groups";
  sheet?: string;
  parent_column: string;
  // Birinchisi bola nomi, qolganlari ko'rsatiladigan qiymatlar.
  columns: ReportTableColumnSpec[];
  // `column_groups` rejimida har bir element — bitta soha va uning shu
  // Excel qatoridagi reja/amalda/foiz kabi ustunlari.
  groups?: {
    label: string;
    columns: ReportTableColumnSpec[];
  }[];
  sort_by?: string;
  aggregate: ReportAggregate;
  direction: ReportTableDirection;
  limit?: number;
  row_from?: number | null;
  row_to?: number | null;
  skip_totals?: boolean;
}

export type ReportTableFilterOperator = "gt" | "gte" | "lt" | "lte" | "eq" | "ne" | "contains";

export interface ReportTableFilterSpec {
  column: string;
  operator: ReportTableFilterOperator;
  value: number | string;
}

export interface ReportBannerSectorSpec {
  label: string;
  sheet?: string;
  row_column?: string;
  row_value?: string;
  plan_column: string;
  fact_column: string;
  percent_column: string;
  values?: Record<string, string>;
}

export type ReportBannerColumnKey = "percent" | "plan" | "fact" | "difference";

export interface ReportBannerColumnSpec {
  key: string;
  label: string;
  source?: "excel" | "manual";
  manual_value?: number | null;
  sheet?: string;
  row_column?: string;
  row_value?: string;
  column?: string;
  calculation?: "source" | "difference";
  plan_column?: string;
  fact_column?: string;
  unit?: string;
  decimal_places?: number | null;
  value_format?: "auto" | "raw";
  percent_mode?: "fraction" | "points";
}

/** Davr banneri: umumiy ko'rsatkichlar, ochiladigan sohalar va past hududlar. */
export interface ReportBannerSpec {
  title: string;
  sheet?: string;
  sheets?: string[];
  total_row_column: string;
  total_row_value: string;
  plan_column: string;
  fact_column: string;
  percent_column: string;
  columns: ReportBannerColumnSpec[];
  /** Ko'rsatkichlarni 1–4 gorizontal qatorga bo'lib ko'rsatadi. */
  row_count?: number;
  value_font_size?: number;
  value_font_weight?: "medium" | "semibold" | "bold" | "extrabold" | "black";
  label_position?: "top" | "bottom";
  label_font_size?: number;
  sectors_title?: string;
  /** Bo'sh/yo'q bo'lsa eski dashboardlardagi kabi barcha banner ustunlari. */
  sector_columns?: string[] | null;
  sectors: ReportBannerSectorSpec[];
  mini_table?: ReportTableSpec | null;
  rank_by?: "percent" | "plan" | "fact" | "difference" | null;
  region_column: string;
  region_plan_column: string;
  region_fact_column: string;
  region_percent_column: string;
  region_limit?: number;
  unit?: string;
}

export interface ReportDashboardSpec {
  banners: ReportBannerSpec[];
  kpis: ReportKpiSpec[];
  highlights: ReportHighlightSpec[];
  charts: ReportChartSpec[];
  notes: ReportNoteSpec[];
  // `kpis`/`notes` kabi majburiy — tahrirlagichning umumiy ro'yxat amallari
  // (`replace`/`patch`/`move`/`removeAt`) har bir kalitni massiv deb biladi.
  tables: ReportTableSpec[];
}

export interface ReportKpi extends ReportKpiSpec {
  value: number;
  percent_mode?: "fraction" | "points";
  // Ta'rifdagi o'rni — tahrirlagich blokni shu bo'yicha topib o'chiradi.
  index?: number;
}

export interface ReportHighlight {
  title: string;
  direction: "best" | "worst";
  unit: string;
  decimal_places?: number | null;
  value_format?: "auto" | "raw";
  percent_mode?: "fraction" | "points";
  value_column?: string | null;
  category_column?: string | null;
  sheet?: string | null;
  items: { name: string; value: number }[];
  // Ta'rifdagi o'rni — tahrirlagich blokni shu bo'yicha topib tahrirlaydi.
  index?: number;
}

/** Hisoblangan diagramma — `data` recharts uchun tayyor. */
export interface ReportChart {
  type: ReportChartType;
  title: string;
  x_key: string;
  x_label?: string;
  series: string[];
  aggregate?: ReportAggregate;
  unit?: string;
  decimal_places?: number | null;
  value_format?: "auto" | "raw";
  percent_mode?: "fraction" | "points";
  sheet?: string | null;
  data: Record<string, string | number>[];
  index?: number;
}

/** Hisoblangan mini jadval — har bir qiymat Excel katagidan olingan. */
export interface ReportTable {
  title: string;
  direction: ReportTableDirection;
  // Eski hisoblangan dashboardlar bilan moslik.
  unit?: string;
  // Ko'rinadigan ustunlar, tartibda. Birinchisi — nomlar ustuni.
  columns: {
    column: string;
    label: string;
    numeric: boolean;
    calculation?: "source" | "difference";
    unit?: string;
    decimal_places?: number | null;
    value_format?: "auto" | "raw";
    percent_mode?: "fraction" | "points";
  }[];
  sort_by?: string;
  filters?: ReportTableFilterSpec[];
  sheet?: string | null;
  drilldown?: {
    title: string;
    columns: {
      column: string;
      label: string;
      numeric: boolean;
      calculation?: "source" | "difference";
      unit?: string;
      decimal_places?: number | null;
      value_format?: "auto" | "raw";
      percent_mode?: "fraction" | "points";
    }[];
  } | null;
  rows: {
    name: string;
    // Ustun nomi → qiymat (raqamli ustunda son, matnlisida satr).
    values: Record<string, number | string>;
    // Qo'lda kiritilgan qator — raqami fayldan emas.
    manual?: boolean;
    children?: {
      name: string;
      values: Record<string, number | string>;
      formats?: Record<string, {
        unit?: string;
        decimal_places?: number | null;
        value_format?: "auto" | "raw";
        percent_mode?: "fraction" | "points";
        calculation?: "source" | "difference";
      }>;
    }[];
  }[];
  index?: number;
}

export interface ReportBannerMetricSet {
  plan: number | null;
  fact: number | null;
  percent: number | null;
  difference: number | null;
  percent_mode?: "fraction" | "points";
}

export interface ReportBanner {
  title: string;
  sheet?: string | null;
  sheets?: string[];
  unit?: string;
  percent_mode?: "fraction" | "points";
  rank_by?: "percent" | "fact" | "plan" | "difference";
  columns: ReportBannerColumnSpec[];
  /** Ko'rsatkichlarni 1–4 gorizontal qatorga bo'lib ko'rsatadi. */
  row_count?: number;
  value_font_size?: number;
  value_font_weight?: "medium" | "semibold" | "bold" | "extrabold" | "black";
  label_position?: "top" | "bottom";
  label_font_size?: number;
  sectors_title?: string;
  sector_columns?: string[] | null;
  totals: ReportBannerMetricSet;
  values?: Record<string, number | null>;
  sectors: (ReportBannerMetricSet & { label: string; values?: Record<string, number | null> })[];
  regions: (ReportBannerMetricSet & { name: string })[];
  mini_table?: ReportTable | null;
  index?: number;
}

export interface ReportDashboardData {
  banners?: ReportBanner[];
  kpis: ReportKpi[];
  highlights: ReportHighlight[];
  charts?: ReportChart[];
  tables?: ReportTable[];
  notes?: ReportNoteSpec[];
  row_count?: number;
  sheet_name?: string | null;
  sheet_names?: string[];
}

/** Fayldagi bitta varaq — tahrirlash oynasidagi tanlovlar uchun. */
export interface ReportSheet {
  sheet_name: string;
  row_count: number;
  columns: { name: string; type: string }[];
  // Matn ustunlaridagi takrorlanmas qiymatlar — «qaysi qator» tanlovi uchun.
  values?: Record<string, string[]>;
}

export interface DashboardSubmission {
  id: string;
  item_id: string;
  title: string;
  filename: string;
  size_bytes: number;
  user_prompt?: string | null;
  summary_text?: string | null;
  ai_error?: string | null;
  status: DashboardSubmissionStatus;
  author_id: string;
  author_name?: string | null;
  approved_at?: string | null;
  created_at: string;
  updated_at: string;
  // Yuklangan fayldan hisoblangan dashboard (bo'lmasligi mumkin).
  dashboard?: ReportDashboardData | null;
  // Shu yuklamada ishlatilgan ta'rif — tahrirlagich shundan to'ladi.
  //
  // IKKI SHAKL: LLM yo'lida `ReportDashboardSpec` (ustun nomlari), qo'lda
  // yo'lda katak manzilli ta'rif (`version: 3`). Ajratish — `isCellSpec()`.
  dashboard_spec?: ReportDashboardSpec | Record<string, unknown> | null;
  // Fayl shakli shablondan farq qilsa to'ladi (`drift.check`).
  drift?: Record<string, unknown> | null;
}

export interface DashboardItem {
  id: string;
  title: string;
  category_id?: string | null;
  category_name?: string | null;
  assignee_id: string;
  assignee_name?: string | null;
  period: DashboardPeriod;
  deadline_schedule: DashboardDeadlineSchedule;
  has_template: boolean;
  template_filename?: string | null;
  is_active: boolean;
  next_notify_at?: string | null;
  created_at: string;
  updated_at: string;
  submission_count: number;
  // Newest submission inside the current period window, if any.
  latest?: DashboardSubmission | null;
  // Admin tasdiqlagan dashboard ta'rifi. Bo'sh bo'lsa har yuklamada AI o'zi
  // tuzadi; to'ldirilgan bo'lsa har davrda bir xil ko'rinish qaytariladi.
  dashboard_spec?: ReportDashboardSpec | Record<string, unknown> | null;
  // To'ldirilgan bo'lsa — topshiriq QO'LDA quriladigan yo'lda (admin to'rni
  // shablon bilan solishtirib tasdiqlagan).
  confirmed_at?: string | null;
  // Kim yaratgan. O'zi yaratgan topshiriqni xodim o'zi o'chira oladi —
  // front shu maydon bo'yicha «o'chirish» tugmasini ko'rsatadi.
  created_by?: string | null;
}

export interface DashboardSummaryTicket {
  id: string;
  item_id: string;
  title: string;
  summary_text: string;
  category_id?: string | null;
  category_name?: string | null;
  author_id: string;
  author_name?: string | null;
  executor_name?: string | null;
  executor_avatar_url?: string | null;
  upload_overdue?: boolean;
  approved_at?: string | null;
  // The uploaded sheet behind this summary — downloadable from the ticket.
  filename?: string | null;
  size_bytes: number;
  // When the sheet was uploaded; not the same as approved_at.
  uploaded_at?: string | null;
  // Shu faylning raqamli ko'rinishi — asosiy blokda matndan oldin turadi.
  dashboard?: ReportDashboardData | null;
  // Ko'rinish qaysi ta'rifdan chiqqani — admin tahrirlash rejimi shundan
  // boshlanadi.
  dashboard_spec?: ReportDashboardSpec | null;
}

// A dashboard tile. `id` is null for the uncategorised bucket.
export interface DashboardTicketCategory {
  id?: string | null;
  name: string;
  ticket_count: number;
}

// Admin-maintained catalogue of where a task originated. Referenced by
// Task.source_id as an optional dropdown on the create form.
export interface TaskSource {
  id: string;
  name: string;
  // Admin drag-and-drop position; the dashboard table and the create-task
  // dropdown both render in this order.
  sort_order?: number;
  created_at: string;
  task_count?: number;
}

// One row of the dashboard's per-source rollup. `source_id` is null for the
// trailing "Boshqa" row (tasks created before a source was picked).
export interface TaskSourceStat {
  source_id: string | null;
  source_name: string;
  total: number;
  completed: number;
  in_review: number;
  in_progress: number;
  new: number;
  overdue: number;
}

// Cell → drill-down mapping. Mirrors the backend's `bucket` query param.
export type TaskSourceBucket =
  | "total"
  | "new"
  | "in_progress"
  | "completed"
  | "in_review"
  | "overdue";

export interface TaskAssignee {
  user_id: string;
  full_name: string;
  email: string;
  // Kim ekanligi ismning yonida ko'rinsin: lavozim va bo'lim. Ikkalasi ham
  // ixtiyoriy — eski mijozlar ularsiz ham ishlaydi.
  job_title?: string | null;
  department_name?: string | null;
  // Stream-proxy URL; null when the user has no uploaded avatar.
  avatar_url?: string | null;
  is_responsible: boolean;
  status: TaskStatus;
  completed_at?: string;
  // samaradorlik-hpj review wizard state. reviewed_at is the "wizard done"
  // marker — null means the executor still owes an estimate and the watchdog
  // will keep re-nagging them.
  effort_estimate?: EffortRange | null;
  reviewed_at?: string | null;
  priority_ack?: boolean;
  deadline_ack?: boolean;
  // Per-assignee task.assigned FCM delivery state. 'pending' means the
  // Celery push worker hasn't reported back yet. Other values mirror
  // NotificationSendOutcome from the backend.
  notification_outcome?:
    | "pending"
    | "sent"
    | "partial"
    | "failed"
    | "skipped"
    | "no_devices";
  notification_at?: string;
  notification_skip_reason?: string;
}

export interface WorkloadWarning {
  user_id: string;
  full_name: string;
  active_count: number;
}

export interface WorkloadCheck {
  threshold: number;
  entries: WorkloadWarning[];
}

export interface CalendarConflict {
  task_id: string;
  title: string;
  deadline: string;
  priority: TaskPriority;
  status: TaskStatus;
  is_responsible: boolean;
}

// TASK_FLOW.md §11: descendants that auto-cancel when parent is cancelled.
export interface TaskCascadePreviewItem {
  id: string;
  title: string;
  status: TaskStatus;
}

export interface CalendarOverlap {
  user_id: string;
  from: string;
  to: string;
  conflicts: CalendarConflict[];
}

export interface CalendarOverlapSummary {
  user_id: string;
  full_name: string;
  conflicts: CalendarConflict[];
}

export interface Task {
  id: string;
  /** Odam o'qishi uchun global ketma-ket topshiriq raqami. */
  number: number;
  title: string;
  description?: string;
  type: TaskType;
  priority: TaskPriority;
  status: TaskStatus;
  creator_id: string;
  // Topshiriqni kim yaratgani — ism, lavozim, bo'lim. `creator_id` yolg'iz
  // o'zi ekranda hech nima ko'rsatmasdi, har bir ro'yxat foydalanuvchilarni
  // alohida so'rashi kerak bo'lardi.
  creator_name?: string | null;
  creator_job_title?: string | null;
  creator_department_name?: string | null;
  department_id?: string;
  // Optional origin from the admin task_sources catalogue. `source_name` is
  // resolved server-side so ticket views render it without a second fetch.
  source_id?: string | null;
  source_name?: string | null;
  deadline?: string;
  tags: string[];
  total_paused_minutes: number;
  /** Task bo'yicha Telegramga muvaffaqiyatli yetgan xabarlar soni. */
  telegram_delivery_count?: number;
  overdue_reason?: string;
  completed_at?: string;
  cancelled_at?: string | null;
  cancelled_by?: string | null;
  cancellation_reason?: string | null;
  created_at: string;
  updated_at: string;
  assignees: TaskAssignee[];
  supervisors?: TaskAssignee[];
  active_blocker_count: number;
  workload_warnings?: WorkloadWarning[];
  // TASK_FLOW.md §2.2: active sub-state flags surfaced from /tasks endpoint.
  active_flags?: TaskFlagType[];
  // TASK_FLOW.md §11: parent dependency ids that gate LOCKED→ASSIGNED.
  depends_on_ids?: string[];
  // TASK_FLOW.md §9: pending approval pointer (next approver level/round).
  pending_approval?: {
    level: number;
    round: number;
    approver_id: string;
  } | null;
  // projects-l350: latest REJECTED approval surfaced on the Task — persists
  // after the task drops back to in_progress so creator + every assignee in
  // the chain can read the rejector's reason without polling /approvals.
  last_rejection?: LastRejection | null;
  // projects-rl1p: hierarchical creator-chain. NULL → root task.
  parent_task_id?: string | null;
  // projects-raq5: comment thread counters. `last_comment_at` is null when
  // the task has no comments. Unread is computed client-side by comparing
  // against a locally-stored last-seen-at — backend has no read tracking.
  comment_count?: number;
  last_comment_at?: string | null;
  // samaradorlik-3vu: optional dynamic form fields the creator defined.
  // Empty / absent → no form (old behaviour unchanged).
  form_fields?: TaskFormFieldOut[] | null;
}

// projects-l350: latest REJECTED approval surfaced on the Task — persists
// after the task drops back to in_progress so creator + every assignee in
// the chain can see the rejector's reason without polling /approvals.
export interface LastRejection {
  approver_id: string;
  level: number;
  round: number;
  reason?: string | null;
  decided_at?: string | null;
}

// samaradorlik-hpj: review-wizard payload. `requested_deadline` and
// `deadline_ack: true` are mutually exclusive server-side, and a requested
// change needs a reason of >= 3 chars — mirror both client-side so the user
// never sees a raw 422.
export interface TaskReviewSubmit {
  estimate: EffortRange;
  priority_ack: boolean;
  deadline_ack: boolean;
  requested_deadline?: string;
  deadline_reason?: string;
}

export interface TaskReviewResult {
  task_id: string;
  user_id: string;
  effort_estimate: EffortRange;
  reviewed_at: string;
  priority_ack: boolean;
  deadline_ack: boolean;
  // Set when the wizard routed a change into the deadline_requests flow.
  deadline_request_id?: string | null;
  // True when the estimate cannot fit the time left — surface a warning
  // instead of closing the dialog silently.
  estimate_exceeds_deadline: boolean;
}

export interface TaskAncestor {
  id: string;
  title: string;
  status: TaskStatus;
  creator_id: string;
  deadline?: string | null;
}

export interface TaskChild {
  id: string;
  title: string;
  status: TaskStatus;
  creator_id: string;
  deadline?: string | null;
  assignee_ids: string[];
}

// projects-r4x6: recursive descendant of a task. Returned flat with
// parent_task_id so the client rebuilds the subtree for hierarchy drill-down.
export interface TaskDescendant {
  id: string;
  title: string;
  status: TaskStatus;
  creator_id: string;
  parent_task_id?: string | null;
  deadline?: string | null;
  assignee_ids: string[];
}

// projects-q7t9.1: file attachment row on a task. Standalone uploads carry
// response_id=null; files grouped into a TaskResponse share that response's id.
// Status transitions no longer carry attachment_ids — see TaskResponse below.
export interface TaskFile {
  id: string;
  task_id: string;
  user_id: string;
  filename: string;
  size_bytes: number;
  content_type?: string | null;
  response_id?: string | null;
  created_at: string;
}

export interface TaskFileUrl {
  id: string;
  url: string;
  expires_in: number;
}

// projects-q7t9.1: executor's work submission while task is IN_PROGRESS —
// optional comment + linked files. Replaces the prior pattern of bundling
// comment + attachment_ids into the IN_REVIEW status transition.
// projects-3f0g: embedded {id, full_name} so descendant-response consumers
// can render the author without joining the root task's assignees (which
// don't include sub-task executors). `author_id` kept for compatibility.
export interface AuthorRef {
  id: string;
  full_name: string;
}

export interface TaskResponse {
  id: string;
  task_id: string;
  author_id: string;
  author: AuthorRef;
  comment?: string | null;
  created_at: string;
  files: TaskFile[];
  // samaradorlik-6fo: async Gemini relevance analysis (may still be pending).
  relevance_score?: number | null;
  relevance_verdict?: "relevant" | "irrelevant" | null;
  relevance_reasoning?: string | null;
  relevance_status?: "pending" | "done" | "failed";
  analyzed_at?: string | null;
}

// projects-xehn: aggregated descendant TaskResponse with the originating
// sub-task's identity + depth (1 = direct child) so the root view can group
// without an extra metadata round-trip.
export interface DescendantTaskResponse extends TaskResponse {
  sub_task: { id: string; title: string; depth: number };
}

// projects-2jnn.1: free-form thread between executors and creator chain.
// projects-lpsi: edit/delete by author within a 5-minute window. edited_at
// is non-null once the comment has been touched; UI shows "(tahrirlangan)".
export interface TaskComment {
  id: string;
  task_id: string;
  user_id: string;
  author: AuthorRef;
  content: string;
  created_at: string;
  edited_at?: string | null;
}

export interface TaskCommentList {
  total: number;
  page: number;
  page_size: number;
  data: TaskComment[];
}

export interface TaskFlag {
  id: string;
  task_id: string;
  flag_type: TaskFlagType;
  set_at: string;
  set_by?: string | null;
  reason?: string | null;
  resolved_at?: string | null;
  resolved_by?: string | null;
  metadata?: Record<string, unknown> | null;
}

export interface TaskApproval {
  id: string;
  approver_id: string;
  /** Resolved approver display name — approver is often the creator, not in
   *  the assignee list, so clients can't look this up locally. */
  approver_name?: string | null;
  level: number;
  round: number;
  decision: TaskApprovalDecision;
  decided_at?: string | null;
  reason?: string | null;
}

export interface ExecutorRemovalRequest {
  id: string;
  task_id: string;
  executor_id: string;
  reason: string;
  status: ExecutorRemovalRequestStatus;
  decided_by?: string | null;
  decided_at?: string | null;
  decision_reason?: string | null;
  created_at: string;
}

export interface Blocker {
  id: string;
  task_id: string;
  type: BlockerType;
  description: string;
  status: BlockerStatus;
  reporter_id: string;
  resolver_id?: string;
  paused_at?: string;
  resolved_at?: string;
  paused_minutes: number;
  created_at: string;
}

export interface Notification {
  id: string;
  user_id: string;
  type: string;
  title: string;
  body: string;
  data: Record<string, unknown>;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
}

export interface AdminNotificationLogItem {
  id: string;
  user_id: string;
  user_full_name: string;
  user_email: string;
  type: string;
  title: string;
  body: string;
  is_read: boolean;
  read_at: string | null;
  channel: "in_app" | "push" | "email" | "sms";
  created_at: string;
}

export interface AdminNotificationLog {
  items: AdminNotificationLogItem[];
  total: number;
  read: number;
  unread: number;
  page: number;
  page_size: number;
}

export interface AuditLogItem {
  id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  old_data: Record<string, unknown> | null;
  new_data: Record<string, unknown> | null;
  user_id: string | null;
  user_email: string | null;
  user_full_name: string | null;
  ip_address: string | null;
  created_at: string;
}

export interface AuditLogList {
  items: AuditLogItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

// WebSocket event types from Kafka
export interface WsEvent {
  event: string;
  data: Record<string, unknown>;
}

// Audio pipeline WS events (projects-u0qb)
export interface AudioTranscriptPartialData {
  session_id: string;
  chunk_id: string;
  transcript_id: string;
  sequence: number;
  text: string;
  user_id: string;
}

export interface AudioTranscriptFinalData {
  session_id: string;
  transcript_id: string;
  text: string;
  partial_count: number;
  user_id: string;
}

export interface ExtractedTask {
  title: string;
  assignee_role: string | null;
  deadline: string | null;
  priority: "low" | "medium" | "high";
  description: string | null;
}

export interface ExtractedReport {
  type: string;
  department: string | null;
  summary: string;
}

export interface AiTaskCommandsData {
  session_id: string;
  transcript_id: string;
  user_id: string;
  tasks: ExtractedTask[];
  reports: ExtractedReport[];
  raw_json: string;
}

export type AudioSessionStatus = "recording" | "processing" | "done" | "error";

// ---------------------------------------------------------------------------
// District types (Toshkent viloyati tumanlar)
// ---------------------------------------------------------------------------

export interface District {
  id: string;
  name_uz: string;
  name_ru: string;
  name_en: string;
  sort_order: number;
  is_active: boolean;
  created_at: string;
}

// ---------------------------------------------------------------------------
// Startup module types
// ---------------------------------------------------------------------------

export type StartupStatus = "idea" | "mvp" | "dev" | "prod";

export interface StartupLink {
  id: string;
  startup_id: string;
  url: string;
  label: string | null;
  created_at: string;
}

export interface StartupFile {
  id: string;
  startup_id: string;
  filename: string;
  size_bytes: number;
  content_type: string;
  created_at: string;
}

export interface StartupMember {
  id: string;
  startup_id: string;
  name: string;
  role_label: string;
  bio: string | null;
  created_at: string;
}

export interface StartupStatusChange {
  id: string;
  startup_id: string;
  from_status: StartupStatus | null;
  to_status: StartupStatus;
  note: string | null;
  created_at: string;
}

export interface Startup {
  id: string;
  title: string;
  idea: string;
  status: StartupStatus;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
  district_id: string | null;
  district_name: string | null;
  links: StartupLink[];
  files: StartupFile[];
  members: StartupMember[];
  status_changes: StartupStatusChange[];
}

export interface MemberNamePreview {
  name: string;
  role_label: string;
}

export interface StartupListItem {
  id: string;
  title: string;
  idea_preview: string;
  status: StartupStatus;
  created_at: string;
  updated_at: string;
  link_count: number;
  file_count: number;
  member_count: number;
  member_previews: MemberNamePreview[];
  district_id: string | null;
  district_name: string | null;
}

export interface StartupListResponse {
  items: StartupListItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface StartupListParams {
  status?: StartupStatus;
  q?: string;
  limit?: number;
  offset?: number;
}

export interface StartupCreateBody {
  title: string;
  idea: string;
  district_id: string;  // REQUIRED on create
  status?: StartupStatus;  // defaults to "idea" server-side
  initial_links?: Array<{ url: string; label?: string | null }>;
  initial_members?: Array<{ name: string; role_label: string; bio?: string | null }>;
}

export interface StartupUpdateBody {
  title?: string;
  idea?: string;
  district_id?: string;
}

export interface StartupStatusUpdateBody {
  to_status: StartupStatus;
  note?: string | null;
}

export interface StartupMemberCreateBody {
  name: string;
  role_label: string;
  bio?: string | null;
}

export interface StartupMemberUpdateBody {
  role_label?: string;
  bio?: string | null;
}

// ---------------------------------------------------------------------------
// Initiative module types
// ---------------------------------------------------------------------------

export type InitiativeStatus = "draft" | "new" | "approved" | "rejected";

export interface InitiativeFile {
  id: string;
  initiative_id: string;
  filename: string;
  size_bytes: number;
  content_type: string;
  uploaded_by: string;
  created_at: string;
}

export interface InitiativeShare {
  id: string;
  initiative_id: string;
  target_department_id: string | null;
  target_user_id: string | null;
  shared_by: string;
  shared_at: string;
}

export interface InitiativeStatusChange {
  id: string;
  initiative_id: string;
  from_status: InitiativeStatus | null;
  to_status: InitiativeStatus;
  actor_user_id: string;
  reason: string | null;
  created_at: string;
}

export interface InitiativeCreator {
  id: string;
  full_name: string;
  role: string;
  department_id: string | null;
}

export interface Initiative {
  id: string;
  title: string;
  body: string;
  status: InitiativeStatus;
  creator_user_id: string;
  department_id: string | null;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
  creator?: InitiativeCreator;
  files: InitiativeFile[];
  shares: InitiativeShare[];
  status_changes: InitiativeStatusChange[];
}

export interface InitiativeListItem {
  id: string;
  title: string;
  body_preview: string;
  status: InitiativeStatus;
  creator_user_id: string;
  creator_name?: string;
  department_id: string | null;
  file_count: number;
  created_at: string;
  updated_at: string;
  /** true if current user received this via share (vs. being the creator) */
  is_shared?: boolean;
}

export interface InitiativeListResponse {
  items: InitiativeListItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface InitiativeCreateBody {
  title: string;
  body: string;
}

export interface InitiativeUpdateBody {
  title?: string;
  body?: string;
}

export interface InitiativeDecideBody {
  decision: "approved" | "rejected";
  reason?: string | null;
}

export interface InitiativeShareBody {
  department_ids?: string[];
  user_ids?: string[];
}

export interface InitiativeKpiMonth {
  month: string; // "YYYY-MM"
  count: number;
}

export interface InitiativeKpi {
  total: number;
  draft: number;
  new: number;
  approved: number;
  rejected: number;
  approval_rate: number; // 0.0–1.0
  trend: InitiativeKpiMonth[];
}

// samaradorlik voice-task: response shape from POST /tasks/voice-draft.
// `deadline` is a bare ISO date "YYYY-MM-DD" when present, never a datetime.
export interface VoiceTaskDraft {
  transcript: string;
  title: string;
  description: string;
  priority: "high" | "medium" | "low";
  deadline: string | null;
}

// AI ovozli tahlil (Yandex SpeechKit + YandexGPT). Foydalanuvchi topshiriqlar
// haqida so'raydi; javob matn + OggOpus base64 ko'rinishida qaytadi.
// TTS ishlamay qolsa audio_b64 null bo'ladi, matn baribir keladi.
export interface VoiceAskAnswer {
  question: string;
  answer: string;
  audio_b64: string | null;
  navigation?: { url: string; label: string } | null;
  message_draft?: {
    title: string;
    body: string;
    user_ids: string[];
    recipients: string[];
  } | null;
}

export interface VoiceSummary {
  text: string;
  audio_b64: string | null;
}

export interface VoiceStatus {
  enabled: boolean;
}

// samaradorlik-3vu: dynamic form fields attached to a task by the creator.
// Executors fill these in when submitting a TaskResponse.
export type TaskFormFieldType = "number" | "file";

export interface TaskFormFieldCreate {
  field_type: TaskFormFieldType;
  label: string;              // 1-255 chars
  order: number;               // array index on create
  required: boolean;           // default true
  sample_file_minio_key?: string | null;  // FILE fields only
  sample_file_name?: string | null;
  instructions?: string | null;  // guidance shown to executor
}

export interface TaskFormFieldOut extends TaskFormFieldCreate {
  id: string;   // UUID
  task_id: string;
  created_at: string;
}

// Executor's per-field submission value.
export interface FieldValueCreate {
  field_id: string;  // UUID of TaskFormFieldOut.id
  number_value?: number | null;   // for number fields
  file_id?: string | null;        // for file fields — a TaskFile already uploaded to this task
}

export type KanbanSort = "deadline" | "priority" | "created_at";

export interface KanbanViewConfig {
  filters?: {
    priority?: TaskPriority | null;
    type?: TaskType | null;
    assignee_id?: string | null;
    search?: string;
  };
  visible_columns?: TaskStatus[];
  sort?: KanbanSort;
}

export type RecurrenceType = "daily" | "weekly" | "monthly" | "quarterly";

export interface TaskRecurrence {
  id: string;
  name: string;
  description?: string;
  cron_expr: string;
  timezone: string;
  template_task_id: string;
  created_by: string;
  deadline_offset_hours: number;
  active: boolean;
  last_run_at?: string;
  next_run_at?: string;
  created_at: string;
  updated_at: string;
  // Structured recurrence fields (null on legacy rows)
  recurrence_type?: RecurrenceType | null;
  time_of_day?: string | null;
  day_of_week?: number | null;
  day_of_month?: number | null;
  quarter_start_month?: number[] | null;
}

export interface WorkConfig {
  work_start_hour: number;
  work_end_hour: number;
  work_days: number[]; // 0=Mon..6=Sun
  timezone: string;
  updated_at?: string | null;
}

export interface Holiday {
  id: string;
  holiday_date: string; // YYYY-MM-DD
  name: string;
  is_recurring: boolean;
}

// Admin-controllable session token TTLs. bootstrap/password-change are
// read-only context (fixed env constants), shown but not editable.
export interface TokenPolicy {
  access_token_ttl_min: number;
  refresh_token_ttl_days: number;
  mobile_refresh_ttl_days: number;
  updated_at?: string | null;
  bootstrap_ttl_min: number;
  password_change_ttl_min: number;
}

export interface TokenPolicyUpdate {
  access_token_ttl_min: number;
  refresh_token_ttl_days: number;
  mobile_refresh_ttl_days: number;
}

export type DeptHolidayOverrideKind = "add" | "skip";

export interface DepartmentWorkConfigOverride {
  department_id: string;
  work_start_hour: number | null;
  work_end_hour: number | null;
  work_days: number[] | null;
  timezone: string | null;
  updated_at: string | null;
}

export interface DepartmentWorkConfigUpdate {
  work_start_hour?: number | null;
  work_end_hour?: number | null;
  work_days?: number[] | null;
  timezone?: string | null;
}

export interface DepartmentHolidayOverride {
  id: string;
  department_id: string;
  holiday_date: string; // YYYY-MM-DD
  kind: DeptHolidayOverrideKind;
  name: string | null;
}

export type GranteeType = "user" | "role";

export interface TaskHistoryEntry {
  id: string;
  action: string;
  old_data?: Record<string, unknown> | null;
  new_data?: Record<string, unknown> | null;
  user_id?: string | null;
  user_email?: string | null;
  created_at: string;
}

export interface TaskHistoryGrant {
  id: string;
  task_id: string;
  grantee_type: GranteeType;
  grantee_id: string;
  granted_by: string;
  granter_email?: string | null;
  granter_name?: string | null;
  granted_at: string;
}

// projects-g8yb: system-wide task-history grant. Grantee (user UUID or role
// value) gets read access to every task's history.
export interface TaskHistoryGlobalGrant {
  id: string;
  grantee_type: GranteeType;
  grantee_id: string;
  grantee_label: string;
  grantee_email?: string | null;
  granted_by: string;
  granter_email?: string | null;
  granter_name?: string | null;
  granted_at: string;
}

export type PushPriority = "high" | "normal" | "low";
export type IOSInterruptionLevel =
  | "active"
  | "passive"
  | "time_sensitive"
  | "critical";

export interface NotificationPolicy {
  event_type: string;
  enabled: boolean;
  priority: PushPriority;
  ttl_seconds: number;
  android_channel_id: string | null;
  ios_interruption_level: IOSInterruptionLevel;
  require_biometric_unlock: boolean;
  quiet_hours_start: number | null;
  quiet_hours_end: number | null;
  quiet_hours_respect: boolean;
  updated_at?: string | null;
  last_modified_by_email?: string | null;
}

export interface NotificationPolicyUpdate {
  enabled: boolean;
  priority: PushPriority;
  ttl_seconds: number;
  android_channel_id?: string | null;
  ios_interruption_level: IOSInterruptionLevel;
  require_biometric_unlock: boolean;
  quiet_hours_start?: number | null;
  quiet_hours_end?: number | null;
  quiet_hours_respect: boolean;
}

export interface SavedView {
  id: string;
  user_id: string;
  scope: string;
  name: string;
  config: KanbanViewConfig;
  created_at: string;
  updated_at: string;
}

export type NotificationSendSource = "manual" | "system" | "scheduled";
export type NotificationSendOutcome =
  | "sent"
  | "partial"
  | "failed"
  | "skipped"
  | "no_devices";

export interface NotificationSendLogItem {
  id: string;
  event_type: string;
  source: NotificationSendSource;
  sender_id: string | null;
  sender_email: string | null;
  sender_full_name: string | null;
  recipient_user_id: string | null;
  recipient_email: string | null;
  recipient_full_name: string | null;
  recipient_count: number;
  success_count: number;
  failed_count: number;
  revoked_count: number;
  outcome: NotificationSendOutcome;
  skip_reason: string | null;
  delayed_seconds: number | null;
  error_summary: string | null;
  triggered_at: string;
}

export interface NotificationSendLogList {
  items: NotificationSendLogItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface EventTypeBreakdown {
  event_type: string;
  sends: number;
  success: number;
  failed: number;
  revoked: number;
}

export interface NotificationSendMetrics {
  window_hours: number;
  total_sends: number;
  delivered: number;
  failed: number;
  skipped: number;
  no_devices: number;
  quiet_hours_skips: number;
  revoked_tokens: number;
  failure_rate: number;
  revoked_token_rate: number;
  top_failing_events: EventTypeBreakdown[];
  recent_failures: NotificationSendLogItem[];
}
