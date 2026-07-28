// ─── New core backend types ────────────────────────────────────────────────────

export type Member = {
  id: string; // uuid
  full_name: string;
  role: string; // e.g. "bolim_boshlighi" | "xodim" | ...
  level: number;
  username: string;
  department_id: string | null;
  department_name: string | null;
  has_department_view: boolean;
};

export type Office = {
  scope: "top" | "department";
  owner: Member;
  members: Member[];
};

export type DeptStructure = {
  department: { id: string; name: string; code: string };
  head: Member | null;
  members: Member[];
  children: { id: string; name: string }[];
};

export type SessionMessage = {
  role: "user" | "kotib" | "xodim";
  name: string;
  text: string;
  ts: string;
  task_id?: string;
};

export type SessionTask = {
  id: string;
  title: string;
  description: string;
  priority: "high" | "medium" | "low";
  assignee_id: string;
  assignee_name: string;
  deadline: string | null;
};

export type SessionStatus =
  | "uploaded"
  | "processing"
  | "transcribing"
  | "summarizing"
  | "done"
  | "failed";
export type SessionSourceType = "audio" | "chat" | "document";

export type Session = {
  id: string;
  source_type: SessionSourceType;
  status: SessionStatus;
  transcript: string | null;
  summary: string | null;
  error_message: string | null;
  messages: SessionMessage[];
  tasks: SessionTask[];
  created_at: string;
};

export type SessionListItem = {
  id: string;
  source_type: SessionSourceType;
  status: SessionStatus;
  summary: string | null;
  task_count: number;
  created_at: string;
};

// ─── Legacy types (kept for OfficeCanvas / ActivityLog / DeputyTaskGroup / TaskCard compatibility) ──

/** @deprecated Use Member instead for new code */
export type Deputy = {
  id: string | number; // real member uuid (string) when sourced from the office API
  full_name: string;
  position: string;
  responsibility_areas: string[];
  phone: string | null;
  email: string | null;
  is_governor: boolean;
  avatar_url?: string | null;
};

export type TaskPriority = "yuqori" | "o'rta" | "past";
export type TaskStatus = "yangi" | "jarayonda" | "bajarildi";

/** @deprecated Use SessionTask instead for new code */
export type Task = {
  id: number;
  recording_id: string;
  deputy_id: number;
  deputy: Deputy;
  title: string;
  description: string;
  priority: TaskPriority;
  due_date: string | null;
  status: TaskStatus;
  letter_text: string | null;
  created_at: string;
  updated_at: string;
};

export interface TaskStats {
  total: number;
  yangi: number;
  jarayonda: number;
  bajarildi: number;
}

export type LetterResponse = {
  task_id: number;
  letter_text: string;
  deputy_name: string;
  deputy_position: string;
};

export type RecordingStatus =
  | "uploaded"
  | "transcribing"
  | "summarizing"
  | "done"
  | "failed";

export type SourceType = "audio" | "document";

/** @deprecated Use Session instead for new code */
export type Recording = {
  id: string;
  audio_gcs_uri: string;
  audio_duration_sec: number | null;
  transcript: string | null;
  summary: string | null;
  status: RecordingStatus;
  error_message: string | null;
  mode: "batch" | "streaming";
  source_type: SourceType;
  source_filename: string | null;
  tasks: Task[];
  created_at: string;
  updated_at: string;
};

export type ApiResponse<T> = {
  success: boolean;
  data: T;
  error: string | null;
};

export type SSEEvent = {
  event: string;
  data: string | RecordingStatus | unknown;
};

// Recorder state machine
export type RecorderState =
  | "idle"
  | "recording"
  | "paused"
  | "stopped"
  | "uploading"
  | "processing"
  | "done"
  // Optimistic "still processing in the background" state. Set when the audio
  // upload times out client-side: /sessions/audio is synchronous and the server
  // is almost certainly still running the Gemini STT+LLM pipeline, so a hard
  // error would be misleading. Mirrors mobile VoiceStage.Background.
  | "background"
  | "error";
