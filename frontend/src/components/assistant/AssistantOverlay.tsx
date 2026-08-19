"use client";

/**
 * AssistantOverlay — o'ngdan chiqadigan Liquid Glass panel.
 *
 * Bitta yuborish, uchta to'ldirish usuli: ovoz, matn, fayl. Qaysi tugma
 * bosilgani faqat qaysi bo'lim ochiq turishini belgilaydi — foydalanuvchi
 * istagan kombinatsiyani yubora oladi.
 *
 * Ovoz: `@/vo/lib/recorder` — "Ovoz buyruq" oqimidagi AYNAN o'sha
 * `RecorderService`. Bir xil ruxsat so'rovi, bir xil audio cheklovlari,
 * bir xil `destroy()` tozalash. Har bir chiqish yo'lida oqim yopiladi.
 *
 * Yuborilmagan matn `localStorage` da saqlanadi — tarmoq uzilsa ham yozilgan
 * matn yo'qolmaydi. Fayllarni brauzer xotirasida saqlab bo'lmaydi, shuning
 * uchun ular qaytadan tanlanishi kerak (matnda shu aytiladi).
 */

import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { MSIcon } from "@/components/ui/ms-icon";
import { RecorderService } from "@/vo/lib/recorder";
import { taskSourcesApi, usersApi } from "@hokimiyat/shared/api";
import type { TaskSource, User } from "@hokimiyat/shared/types";
import {
  submitAssistantWithProgress,
  submitQuickVoiceTask,
  type Draft,
} from "@/lib/assistantApi";
import { AssigneePicker, type PickedUser } from "./AssigneePicker";

import styles from "./assistant.module.css";
import { S, formatElapsed } from "./strings";
import type { AssistantMode } from "./AssistantDock";

const DRAFT_KEY = "assistant.compose.draft";
const MAX_FILES = 10;
const MAX_FILES_WITH_AUDIO = 9;
const MAX_FILE_MB = 25;
// Edge proxy accepts 30M per request, so the whole submission (audio + files)
// is capped just under it — the server enforces the same number.
const MAX_TOTAL_MB = 28;
const FOCUSABLE =
  'a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';

type Stage = "compose" | "sending" | "success" | "error";
type Confirm = null | "reset" | "exit";

interface Props {
  open: boolean;
  mode: AssistantMode;
  onModeChange: (m: AssistantMode) => void;
  onRecordingChange: (recording: boolean) => void;
  onClose: () => void;
  onClosed: () => void;
}

export default function AssistantOverlay({
  open,
  mode,
  onModeChange,
  onRecordingChange,
  onClose,
  onClosed,
}: Props) {
  const panelRef = useRef<HTMLDivElement>(null);
  const restoreTo = useRef<HTMLElement | null>(null);
  const recorderRef = useRef<RecorderService | null>(null);
  const titleId = useId();
  const descId = useId();

  const [stage, setStage] = useState<Stage>("compose");
  const [confirm, setConfirm] = useState<Confirm>(null);
  const [recording, setRecording] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [audio, setAudio] = useState<Blob | null>(null);
  const [text, setText] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Draft | null>(null);
  // Yuklash foizi — BUTUN yuborish uchun (ovoz + matn + fayllar bitta
  // so'rovda ketadi). Sabab `submitAssistantWithProgress` da yozilgan.
  const [progress, setProgress] = useState(0);
  const uploading = stage === "sending";
  // Mikrofonning haqiqiy darajasi (0..1) va uzoq jimlik ogohlantirishi.
  const [level, setLevel] = useState(0);
  const [silentTooLong, setSilentTooLong] = useState(false);
  const [quickAssigneeIds, setQuickAssigneeIds] = useState<string[]>([]);
  const [quickAssignees, setQuickAssignees] = useState<PickedUser[]>([]);
  const [quickSending, setQuickSending] = useState(false);
  const [quickTaskId, setQuickTaskId] = useState<string | null>(null);
  const [quickQueueFailed, setQuickQueueFailed] = useState(false);
  const [sourceId, setSourceId] = useState("");

  const { data: me } = useQuery<User>({
    queryKey: ["users", "me"],
    queryFn: () => usersApi.me().then((response) => response.data as User),
    enabled: open,
  });
  const { data: taskSources } = useQuery<TaskSource[]>({
    queryKey: ["task-sources"],
    queryFn: () => taskSourcesApi.list().then((response) => response.data as TaskSource[]),
    enabled: open,
  });

  useEffect(() => {
    if (open) setSourceId(me?.default_task_source_id ?? "");
  }, [open, me?.default_task_source_id]);

  // Yozuv ketayotgan bo'lsa ham mazmun bor: "Jo'natish" avval yozuvni
  // to'xtatadi, keyin yuboradi.
  const hasContent =
    !!audio || recording || text.trim().length > 0 || files.length > 0;

  // ── Saqlangan matn (tarmoq uzilishi / tasodifiy yopilish) ──────────────
  useEffect(() => {
    if (!open) return;
    try {
      const raw = window.localStorage.getItem(DRAFT_KEY);
      if (raw) setText(raw);
    } catch {
      /* xotira yopiq — muhim emas */
    }
  }, [open]);

  useEffect(() => {
    try {
      if (text.trim()) window.localStorage.setItem(DRAFT_KEY, text);
      else window.localStorage.removeItem(DRAFT_KEY);
    } catch {
      /* xotira yopiq */
    }
  }, [text]);

  // ── Mikrofon oqimini har qanday holatda bo'shatish ─────────────────────
  //
  // `onRecordingChange` ni ref orqali o'qiymiz, chunki ota-komponent uni
  // beqaror (har renderda yangi) funksiya sifatida uzatishi mumkin. Agar u
  // to'g'ridan-to'g'ri bog'liqlik bo'lsa, `releaseMic` har renderda yangi
  // identifikator oladi.
  const onRecordingChangeRef = useRef(onRecordingChange);
  useEffect(() => {
    onRecordingChangeRef.current = onRecordingChange;
  }, [onRecordingChange]);

  const releaseMic = useCallback(() => {
    recorderRef.current?.destroy();
    recorderRef.current = null;
    setRecording(false);
    onRecordingChangeRef.current(false);
  }, []);

  /**
   * Mikrofonni FAQAT komponent chindan yo'q qilinganda bo'shatamiz.
   *
   * Bu yerda [] bog'liqliklar SHART. Ilgari bu effekt `[releaseMic]` ga
   * bog'liq edi, `releaseMic` esa `onRecordingChange` ga — va ota-komponent
   * uni `onRecordingChange={() => {}}` deb, ya'ni har renderda yangi
   * funksiya sifatida uzatardi. Natijada effekt har renderda qayta ishga
   * tushar, uning TOZALASHI esa endigina yaratilgan `RecorderService` ni
   * darhol `destroy()` qilardi.
   *
   * Ko'ringan alomat aynan shu edi: "Yozib olish" bosilsa hech narsa
   * bo'lmaydi — holat ham o'zgarmaydi, xato ham chiqmaydi, chunki
   * `setRecording(true)` dan keyin o'sha zahoti `setRecording(false)`
   * bajarilardi.
   */
  useEffect(() => {
    return () => {
      recorderRef.current?.destroy();
      recorderRef.current = null;
      onRecordingChangeRef.current(false);
    };
  }, []);

  useEffect(() => {
    if (!recording) return;
    const id = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [recording]);

  /**
   * Haqiqiy mikrofon darajasini o'lchash.
   *
   * `RecorderService` allaqachon `AnalyserNode` yaratadi (`getAnalyser()`),
   * lekin assistent oynasi undan foydalanmasdi — chiziq shunchaki bezak edi.
   * Endi u chindan mikrofondan chiziladi, shuning uchun gapirilmasa
   * qimirlamaydi va xodim buni darhol ko'radi.
   */
  useEffect(() => {
    if (!recording) {
      setLevel(0);
      setSilentTooLong(false);
      return;
    }
    const analyser = recorderRef.current?.getAnalyser();
    if (!analyser) return;

    const buf = new Uint8Array(analyser.frequencyBinCount);
    let raf = 0;
    let quietFrames = 0;
    const tick = () => {
      analyser.getByteTimeDomainData(buf);
      // O'rtacha kvadratik og'ish — 128 markaz (jimlik).
      let sum = 0;
      for (let i = 0; i < buf.length; i += 1) {
        const d = (buf[i] - 128) / 128;
        sum += d * d;
      }
      const rms = Math.sqrt(sum / buf.length);
      setLevel(Math.min(1, rms * 4));
      // ~60 kadr/s da 3 soniya jimlik — 180 kadr.
      quietFrames = rms < 0.012 ? quietFrames + 1 : 0;
      setSilentTooLong(quietFrames > 180);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [recording]);

  const startRecording = useCallback(async () => {
    if (recorderRef.current) return; // ikkita yozuv bir vaqtda — hech qachon
    setError(null);
    if (files.length > MAX_FILES_WITH_AUDIO) {
      setError(S.fileTooMany(MAX_FILES_WITH_AUDIO));
      return;
    }
    // `getUserMedia` faqat xavfsiz kontekstda mavjud (HTTPS yoki localhost).
    // HTTP orqali ochilganda `navigator.mediaDevices` butunlay `undefined`
    // bo'ladi — bu ruxsat rad etilishi emas, shuning uchun matni ham boshqa.
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setError(S.micInsecure);
      return;
    }
    const svc = new RecorderService();
    recorderRef.current = svc;
    try {
      await svc.init();
      svc.start();
      setElapsed(0);
      setRecording(true);
      onRecordingChangeRef.current(true);
    } catch {
      releaseMic();
      setError(S.micDenied);
    }
  }, [files.length, releaseMic]);

  /**
   * To'xtatadi va yozilgan blobni QAYTARADI. Qaytarish shart: `doSend`
   * yozuv ketayotganda ham chaqirilishi mumkin, `audio` holati esa o'sha
   * render davomida hali eski (null) bo'ladi — natijada ovoz yuborilmay
   * yo'qolardi.
   */
  const stopRecording = useCallback(async (): Promise<Blob | null> => {
    const svc = recorderRef.current;
    if (!svc) return null;
    try {
      const blob = await svc.stop();
      const kept = blob.size > 0 ? blob : null;
      setAudio(kept);
      return kept;
    } catch {
      setError(S.micDenied);
      return null;
    } finally {
      recorderRef.current = null;
      setRecording(false);
      onRecordingChangeRef.current(false);
    }
  }, []);

  // Ovoz rejimida ochilganda mikrofon avtomatik yoqilmaydi — foydalanuvchi
  // "Yozib olish" ni bosadi (hukumat mahsulotida aniq rozilik).

  // ── Fokus va Esc ──────────────────────────────────────────────────────
  useEffect(() => {
    if (!open) return;
    restoreTo.current = (document.activeElement as HTMLElement | null) ?? null;
    const t = window.setTimeout(() => {
      const first = panelRef.current?.querySelector<HTMLElement>(FOCUSABLE);
      (first ?? panelRef.current)?.focus();
    }, 40);
    return () => {
      window.clearTimeout(t);
      restoreTo.current?.focus?.();
    };
  }, [open]);

  const requestClose = useCallback(() => {
    if (recording) {
      setConfirm("exit");
      return;
    }
    if (hasContent && stage === "compose") {
      setConfirm("exit");
      return;
    }
    releaseMic();
    onClose();
  }, [recording, hasContent, stage, releaseMic, onClose]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        if (confirm) setConfirm(null);
        else requestClose();
        return;
      }
      if (e.key !== "Tab") return;
      const panel = panelRef.current;
      if (!panel) return;
      const items = Array.from(panel.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
        (el) => el.offsetParent !== null,
      );
      if (items.length === 0) {
        e.preventDefault();
        panel.focus();
        return;
      }
      const first = items[0];
      const last = items[items.length - 1];
      const active = document.activeElement as HTMLElement | null;
      if (e.shiftKey && (active === first || active === panel)) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && active === last) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown, true);
    return () => document.removeEventListener("keydown", onKeyDown, true);
  }, [open, confirm, requestClose]);

  // ── Fayllar ───────────────────────────────────────────────────────────
  const addFiles = useCallback(
    (picked: FileList | null) => {
      if (!picked || picked.length === 0) return;
      setError(null);
      const next = [...files];
      const maxFiles = audio || recording ? MAX_FILES_WITH_AUDIO : MAX_FILES;
      for (const f of Array.from(picked)) {
        if (next.length >= maxFiles) {
          setError(S.fileTooMany(maxFiles));
          break;
        }
        if (f.size > MAX_FILE_MB * 1024 * 1024) {
          setError(S.fileTooBig(f.name));
          continue;
        }
        next.push(f);
      }
      setFiles(next);
    },
    [audio, files, recording],
  );

  const removeFile = useCallback((idx: number) => {
    setFiles((prev) => prev.filter((_, i) => i !== idx));
  }, []);

  // ── Yuborish ──────────────────────────────────────────────────────────
  const doSend = useCallback(async () => {
    // Avval to'xtatamiz — blob shu yerdan olinadi, holatdan emas (holat
    // shu render davomida yangilanmaydi).
    const outgoingAudio = recording ? await stopRecording() : audio;
    if (!outgoingAudio && !text.trim() && files.length === 0) {
      setError(S.emptyBody);
      return;
    }
    if (outgoingAudio && files.length > MAX_FILES_WITH_AUDIO) {
      setError(S.fileTooMany(MAX_FILES_WITH_AUDIO));
      return;
    }
    const totalBytes =
      (outgoingAudio?.size ?? 0) + files.reduce((sum, f) => sum + f.size, 0);
    if (totalBytes > MAX_TOTAL_MB * 1024 * 1024) {
      setError(S.totalTooBig(MAX_TOTAL_MB));
      return;
    }
    setStage("sending");
    setError(null);
    setProgress(0);
    try {
      const draft = await submitAssistantWithProgress(
        {
          text: text.trim() || undefined,
          audio: outgoingAudio,
          files,
          sourceId: sourceId || null,
        },
        setProgress,
      );
      setResult(draft);
      setStage("success");
      // Muvaffaqiyatli yuborilgach mahalliy qoralama kerak emas.
      try {
        window.localStorage.removeItem(DRAFT_KEY);
      } catch {
        /* xotira yopiq */
      }
    } catch (err) {
      // Mazmun ataylab tozalanmaydi — qayta urinish mumkin bo'lsin.
      setStage("error");
      setError(
        typeof navigator !== "undefined" && !navigator.onLine
          ? S.offline
          : err instanceof Error
            ? err.message
            : S.errorTitle,
      );
    } finally {
      releaseMic();
    }
  }, [recording, stopRecording, text, audio, files, releaseMic]);

  const doQuickSend = useCallback(async () => {
    if (quickSending) return;
    setQuickSending(true);
    const outgoingAudio = recording ? await stopRecording() : audio;
    if (!outgoingAudio && !text.trim() && files.length === 0) {
      setError(S.emptyBody);
      setQuickSending(false);
      return;
    }
    if (outgoingAudio && files.length > MAX_FILES_WITH_AUDIO) {
      setError(S.fileTooMany(MAX_FILES_WITH_AUDIO));
      setQuickSending(false);
      return;
    }
    if (quickAssigneeIds.length === 0) {
      setError("Kamida bitta ijrochi tanlang.");
      setQuickSending(false);
      return;
    }
    const totalBytes =
      (outgoingAudio?.size ?? 0) + files.reduce((sum, file) => sum + file.size, 0);
    if (totalBytes > MAX_TOTAL_MB * 1024 * 1024) {
      setError(S.totalTooBig(MAX_TOTAL_MB));
      setQuickSending(false);
      return;
    }
    setError(null);
    try {
      const created = await submitQuickVoiceTask(
        {
          text: text.trim() || undefined,
          audio: outgoingAudio,
          files,
          sourceId: sourceId || null,
        },
        quickAssigneeIds,
      );
      setQuickTaskId(created.id);
      setQuickQueueFailed(created.analysis_status === "queue_failed");
      setStage("success");
      try {
        window.localStorage.removeItem(DRAFT_KEY);
      } catch {
        /* xotira yopiq */
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tezkor topshiriqni yuborib bo'lmadi");
    } finally {
      setQuickSending(false);
      releaseMic();
    }
  }, [quickSending, recording, stopRecording, audio, text, files, sourceId, quickAssigneeIds, releaseMic]);

  const doReset = useCallback(() => {
    releaseMic();
    setAudio(null);
    setText("");
    setFiles([]);
    setElapsed(0);
    setError(null);
    setStage("compose");
    setResult(null);
    setQuickAssigneeIds([]);
    setQuickAssignees([]);
    setQuickTaskId(null);
    setQuickQueueFailed(false);
    setSourceId(me?.default_task_source_id ?? "");
    try {
      window.localStorage.removeItem(DRAFT_KEY);
    } catch {
      /* xotira yopiq */
    }
  }, [releaseMic, me?.default_task_source_id]);

  const announce = useMemo(() => {
    if (stage === "sending") return S.sending;
    if (stage === "success") return S.successTitle;
    if (stage === "error") return S.errorTitle;
    if (recording) return S.recording;
    return S.idleTitle;
  }, [stage, recording]);

  if (!open) {
    // Chiqish animatsiyasi yo'q holatda ham ota-komponent ajratishi uchun.
    queueMicrotask(onClosed);
    return null;
  }

  return (
    <>
      <div className={styles.scrim} onClick={requestClose} aria-hidden="true" />
      <div
        ref={panelRef}
        className={`${styles.panel} ${styles.stageEnter}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={descId}
        tabIndex={-1}
      >
        {/* Sarlavha */}
        <div className="flex items-start justify-between gap-3 px-5 pt-5">
          <div className="min-w-0">
            <h2 id={titleId} className="text-[15px] font-semibold leading-6 text-[#101010]">
              {S.panelTitle}
            </h2>
            <p id={descId} className="mt-0.5 text-[11px] font-medium leading-4 text-[#5f5f5f]">
              {S.panelSubtitle}
            </p>
          </div>
          <button
            type="button"
            onClick={requestClose}
            aria-label={S.closeAria}
            className={`${styles.focusable} -mr-1 -mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] text-[#5c5c5c] transition-colors hover:bg-black/5 hover:text-[#101010]`}
          >
            <MSIcon name="close" aria-hidden="true" className="h-5 w-5" />
          </button>
        </div>

        <div className="mx-5 mt-4 h-px bg-[#154273]/10" aria-hidden="true" />

        {/* Mazmun */}
        <div className="min-h-0 flex-1 overflow-y-auto scroll-thin px-5 py-4">
          {stage === "success" ? (
            <SuccessView
              draft={result}
              quickTaskId={quickTaskId}
              quickQueueFailed={quickQueueFailed}
              onNavigate={onClose}
            />
          ) : stage === "sending" ? (
            <SendingView />
          ) : (
            <ComposeView
              level={level}
              silentTooLong={silentTooLong}
              uploading={uploading}
              progress={progress}
              mode={mode}
              onModeChange={onModeChange}
              recording={recording}
              elapsed={elapsed}
              audio={audio}
              text={text}
              files={files}
              error={error}
              quickAssigneeIds={quickAssigneeIds}
              quickAssignees={quickAssignees}
              quickSending={quickSending}
              sourceId={sourceId}
              taskSources={taskSources ?? []}
              onStart={startRecording}
              onStop={stopRecording}
              onDropAudio={() => setAudio(null)}
              onText={setText}
              onFiles={addFiles}
              onRemoveFile={removeFile}
              onQuickAssignees={(ids, picked) => {
                setQuickAssigneeIds(ids);
                setQuickAssignees(picked);
              }}
              onSourceChange={setSourceId}
            />
          )}
        </div>

        {/* Amallar */}
        {stage !== "success" && (
          <div className="flex items-center gap-2 border-t border-[#154273]/10 px-5 py-3">
            <button
              type="button"
              onClick={doQuickSend}
              disabled={!hasContent || quickAssigneeIds.length === 0 || stage === "sending" || quickSending}
              className={`${styles.focusable} inline-flex h-10 items-center justify-center gap-1.5 rounded-[10px] bg-[#15603a] px-4 text-[13px] font-semibold text-white transition-colors hover:bg-[#104d2e] disabled:opacity-50`}
            >
              <MSIcon name={quickSending ? "hourglass_top" : "send"} aria-hidden="true" className="h-4 w-4" />
              {quickSending ? "Yuborilmoqda…" : "Tezkor jo'natish"}
            </button>
            <button
              type="button"
              onClick={() => (hasContent ? setConfirm("reset") : doReset())}
              disabled={quickSending}
              className={`${styles.focusable} inline-flex h-10 items-center justify-center gap-1.5 rounded-[10px] border border-[#d9d9d9] bg-white/70 px-4 text-[13px] font-semibold text-[#1c1c1c] transition-colors hover:bg-white disabled:opacity-50`}
            >
              <MSIcon name="restart_alt" aria-hidden="true" className="h-4 w-4" />
              {audio || recording ? S.reset : S.clear}
            </button>
            <button
              type="button"
              onClick={doSend}
              disabled={!hasContent || stage === "sending" || quickSending}
              className={`${styles.focusable} ml-auto inline-flex h-10 items-center justify-center gap-1.5 rounded-[10px] bg-[#154273] px-4 text-[13px] font-semibold text-white transition-colors hover:bg-[#123a65] disabled:opacity-50`}
            >
              <MSIcon name="send" aria-hidden="true" className="h-4 w-4" />
              Ko'rib chiqishga
            </button>
          </div>
        )}

        <div role="status" aria-live="polite" className="sr-only">
          {announce}
        </div>

        {confirm && (
          <ConfirmDialog
            kind={confirm}
            onCancel={() => setConfirm(null)}
            onConfirm={() => {
              const kind = confirm;
              setConfirm(null);
              if (kind === "reset") doReset();
              else {
                releaseMic();
                onClose();
              }
            }}
          />
        )}
      </div>
    </>
  );
}

// ─── Compose ────────────────────────────────────────────────────────────────

function ComposeView({
  level,
  silentTooLong,
  uploading,
  progress,
  mode,
  onModeChange,
  recording,
  elapsed,
  audio,
  text,
  files,
  error,
  quickAssigneeIds,
  quickAssignees,
  quickSending,
  sourceId,
  taskSources,
  onStart,
  onStop,
  onDropAudio,
  onText,
  onFiles,
  onRemoveFile,
  onQuickAssignees,
  onSourceChange,
}: {
  level: number;
  silentTooLong: boolean;
  uploading: boolean;
  progress: number;
  mode: AssistantMode;
  onModeChange: (m: AssistantMode) => void;
  recording: boolean;
  elapsed: number;
  audio: Blob | null;
  text: string;
  files: File[];
  error: string | null;
  quickAssigneeIds: string[];
  quickAssignees: PickedUser[];
  quickSending: boolean;
  sourceId: string;
  taskSources: TaskSource[];
  onStart: () => void;
  onStop: () => void;
  onDropAudio: () => void;
  onText: (v: string) => void;
  onFiles: (f: FileList | null) => void;
  onRemoveFile: (i: number) => void;
  onQuickAssignees: (ids: string[], picked: PickedUser[]) => void;
  onSourceChange: (sourceId: string) => void;
}) {
  const fileInput = useRef<HTMLInputElement>(null);
  const maxFiles = audio || recording ? MAX_FILES_WITH_AUDIO : MAX_FILES;

  return (
    <div className={`${styles.stageEnter} space-y-4`}>
      <div>
        <h3 className="text-[15px] font-semibold leading-6 text-[#101010]">{S.idleTitle}</h3>
        <p className="mt-1 text-[13px] font-medium leading-[1.55] text-[#4a4a4a]">
          {S.idleBody}
        </p>
      </div>

      {/* Ovoz */}
      <section className={`${styles.card} px-3.5 py-3`} aria-label={S.voiceSection}>
        <div className="flex items-center gap-2">
          <MSIcon name="mic" aria-hidden="true" className="h-4 w-4 text-[#154273]" />
          <span className="text-[13px] font-semibold text-[#1c1c1c]">{S.voiceSection}</span>
          {recording && (
            <span className="ml-auto inline-flex items-center gap-1.5 text-[11px] font-semibold text-[#b3261e]">
              <span className={`${styles.recDot} h-2 w-2 rounded-full bg-[#b3261e]`} />
              {S.recording} · {formatElapsed(elapsed)}
            </span>
          )}
          {!recording && audio && (
            <span className="ml-auto text-[11px] font-medium text-[#15603a]">{S.recorded}</span>
          )}
        </div>

        {/* Jonli tovush ko'rsatkichi.
            Ilgari bu yerda mikrofonga BOG'LANMAGAN bezak animatsiyasi turardi:
            u yozuv jim bo'lsa ham xuddi shunday harakatlanardi, shuning uchun
            hech kim ovoz yozilmayotganini bilmasdi. Endi chiziq haqiqiy
            `AnalyserNode` darajasidan chiziladi — gapirilmasa qimirlamaydi. */}
        {recording && <LevelMeter level={level} silent={silentTooLong} />}

        <div className="mt-3 flex flex-wrap gap-2">
          {recording ? (
            <button
              type="button"
              onClick={onStop}
              className={`${styles.focusable} inline-flex h-9 items-center gap-1.5 rounded-[10px] bg-[#b3261e] px-3 text-[12px] font-semibold text-white hover:bg-[#96201a]`}
            >
              <MSIcon name="stop_circle" aria-hidden="true" className="h-4 w-4" />
              {S.recordStop}
            </button>
          ) : (
            <button
              type="button"
              onClick={() => {
                onModeChange("voice");
                onStart();
              }}
              className={`${styles.focusable} inline-flex h-9 items-center gap-1.5 rounded-[10px] border border-[#d9d9d9] bg-white/70 px-3 text-[12px] font-semibold text-[#1c1c1c] hover:bg-white`}
            >
              <MSIcon name="mic" aria-hidden="true" className="h-4 w-4" />
              {audio ? S.recordAgain : S.recordStart}
            </button>
          )}
          {audio && !recording && (
            <button
              type="button"
              onClick={onDropAudio}
              className={`${styles.focusable} inline-flex h-9 items-center gap-1.5 rounded-[10px] px-3 text-[12px] font-semibold text-[#5c5c5c] hover:bg-black/5`}
            >
              <MSIcon name="delete" aria-hidden="true" className="h-4 w-4" />
              {S.fileRemove}
            </button>
          )}
        </div>
      </section>

      {/* Tezkor yuborish yoki ko'rib chiqishga jo'natish uchun ijrochi tanlash. */}
      <section className={`${styles.card} relative z-30 px-3.5 py-3`} aria-label="Ijrochi">
        <div className="mb-2 flex items-center gap-2">
          <MSIcon name="group_add" aria-hidden="true" className="h-4 w-4 text-[#154273]" />
          <span className="text-[13px] font-semibold text-[#1c1c1c]">Ijrochi</span>
        </div>
        <AssigneePicker
          value={quickAssigneeIds}
          known={quickAssignees}
          disabled={quickSending}
          placeholder="Ism yoki lavozim bo'yicha qidiring"
          emptyHint="Tezkor jo'natish uchun ijrochi tanlang"
          onChange={onQuickAssignees}
        />
      </section>

      <section className={`${styles.card} px-3.5 py-3`} aria-label="Manbaa">
        <label htmlFor="assistant-task-source" className="flex items-center gap-2 text-[13px] font-semibold text-[#1c1c1c]">
          <MSIcon name="source" aria-hidden="true" className="h-4 w-4 text-[#154273]" />
          Manbaa
        </label>
        <select
          id="assistant-task-source"
          value={sourceId}
          disabled={uploading || quickSending}
          onChange={(event) => onSourceChange(event.target.value)}
          className={`${styles.focusable} mt-2 h-9 w-full rounded-[10px] border border-[#d9d9d9] bg-white/80 px-3 text-[13px] text-[#1c1c1c] outline-none focus:border-[#154273] disabled:opacity-50`}
        >
          <option value="">Tanlanmagan</option>
          {taskSources.map((source) => (
            <option key={source.id} value={source.id}>{source.name}</option>
          ))}
        </select>
      </section>

      {/* Matn */}
      <section className={`${styles.card} px-3.5 py-3`} aria-label={S.textSection}>
        <div className="flex items-center gap-2">
          <MSIcon name="edit_note" aria-hidden="true" className="h-4 w-4 text-[#154273]" />
          <span className="text-[13px] font-semibold text-[#1c1c1c]">{S.textSection}</span>
        </div>
        <textarea
          value={text}
          autoFocus={mode === "text"}
          onChange={(e) => onText(e.target.value)}
          placeholder={S.textPlaceholder}
          rows={4}
          className="mt-2 w-full resize-y rounded-[10px] border border-[#d9d9d9] bg-white/80 px-3 py-2 text-[13px] leading-5 text-[#1c1c1c] outline-none focus:border-[#154273]"
        />
      </section>

      {/* Fayllar */}
      <section className={`${styles.card} px-3.5 py-3`} aria-label={S.fileSection}>
        <div className="flex items-center gap-2">
          <MSIcon name="attach_file" aria-hidden="true" className="h-4 w-4 text-[#154273]" />
          <span className="text-[13px] font-semibold text-[#1c1c1c]">{S.fileSection}</span>
          <span className="ml-auto text-[11px] text-[#5f5f5f]">
            {S.fileHint(MAX_FILE_MB, maxFiles)}
          </span>
        </div>

        <input
          ref={fileInput}
          type="file"
          multiple
          className="hidden"
          onChange={(e) => {
            onFiles(e.target.files);
            e.target.value = "";
          }}
        />
        <button
          type="button"
          onClick={() => fileInput.current?.click()}
          className={`${styles.focusable} mt-3 inline-flex h-9 items-center gap-1.5 rounded-[10px] border border-[#d9d9d9] bg-white/70 px-3 text-[12px] font-semibold text-[#1c1c1c] hover:bg-white`}
        >
          <MSIcon name="attach_file" aria-hidden="true" className="h-4 w-4" />
          {S.fileAdd}
        </button>

        {/* Tanlangan fayllar SHU YERDA, darhol ko'rinadi — biriktirganini
            ko'rmagan foydalanuvchi ishlaganini bilolmaydi. Har biri alohida
            qatorda, "3 ta fayl" deb yig'ilmaydi. */}
        {files.length > 0 && (
          <ul className="mt-3 space-y-1.5">
            {files.map((f, i) => (
              <FileRow
                key={`${f.name}-${f.size}-${i}`}
                file={f}
                uploading={uploading}
                onRemove={() => onRemoveFile(i)}
              />
            ))}
          </ul>
        )}

        {uploading && (
          <div className="mt-3">
            <div className="flex items-center justify-between text-[11px] font-medium text-[#154273]">
              <span>{S.fileUploadPercent(progress)}</span>
              <span>{progress}%</span>
            </div>
            <div
              className="mt-1 h-1.5 overflow-hidden rounded-full bg-[#154273]/12"
              role="progressbar"
              aria-valuenow={progress}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label={S.fileUploading}
            >
              <span
                className="block h-full rounded-full bg-[#154273] transition-[width] duration-200"
                style={{ width: `${progress}%` }}
              />
            </div>
          </div>
        )}
      </section>

      {error && (
        <div className="flex items-start gap-2 rounded-[10px] border border-[#b3261e]/30 bg-[#b3261e]/5 px-3 py-2">
          <MSIcon name="error" aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-[#b3261e]" />
          <p className="text-[12px] font-medium leading-[1.5] text-[#b3261e]">{error}</p>
        </div>
      )}
    </div>
  );
}

/**
 * Yozuv paytidagi haqiqiy tovush darajasi.
 *
 * `level` 0..1 — `AnalyserNode` dan o'lchangan. Uzoq vaqt jim tursa xodim
 * ogohlantiriladi: aynan shu holat "yozdim, lekin transkript bo'sh chiqdi"
 * shikoyatining sababi bo'lgan.
 */
function LevelMeter({ level, silent }: { level: number; silent: boolean }) {
  const bars = 28;
  return (
    <div className="mt-3">
      <div className="flex h-8 items-end gap-[3px]" role="presentation">
        {Array.from({ length: bars }, (_, i) => {
          // Markazdagi ustunlar balandroq — tabiiy to'lqin ko'rinishi.
          const weight = 1 - Math.abs(i - (bars - 1) / 2) / ((bars - 1) / 2);
          const h = Math.max(3, level * 32 * (0.45 + 0.55 * weight));
          return (
            <span
              key={i}
              className="w-full rounded-full bg-[#b3261e] transition-[height] duration-75"
              style={{ height: `${h}px`, opacity: 0.45 + level * 0.55 }}
            />
          );
        })}
      </div>
      {silent && (
        <p className="mt-1.5 flex items-start gap-1.5 text-[11px] font-medium leading-[1.45] text-[#b3261e]">
          <MSIcon name="volume_off" aria-hidden="true" className="mt-[1px] h-3.5 w-3.5 shrink-0" />
          {S.micNoSound}
        </p>
      )}
    </div>
  );
}

/** Turi bo'yicha ikonka — nima biriktirilganini bir qarashda bilish uchun. */
function iconForType(type: string, name: string): string {
  const t = (type || "").toLowerCase();
  const ext = name.toLowerCase().split(".").pop() ?? "";
  if (t.startsWith("image/")) return "image";
  if (t.startsWith("audio/")) return "graphic_eq";
  if (t.startsWith("video/")) return "movie";
  if (t === "application/pdf" || ext === "pdf") return "picture_as_pdf";
  if (["doc", "docx", "rtf", "odt"].includes(ext)) return "article";
  if (["xls", "xlsx", "csv", "ods"].includes(ext)) return "table";
  if (["zip", "rar", "7z", "tar", "gz"].includes(ext)) return "folder_zip";
  return "description";
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/**
 * Bitta biriktirilgan fayl: eskiz yoki tur ikonkasi, nom, hajm, olib tashlash.
 *
 * Rasm uchun `createObjectURL` bilan eskiz chiziladi va komponent yo'qolganda
 * `revokeObjectURL` chaqiriladi — aks holda tanlangan har bir rasm yopilgunga
 * qadar xotirada qolib ketardi.
 */
function FileRow({
  file,
  uploading,
  onRemove,
}: {
  file: File;
  uploading: boolean;
  onRemove: () => void;
}) {
  const [thumb, setThumb] = useState<string | null>(null);

  useEffect(() => {
    if (!file.type.startsWith("image/")) return;
    const url = URL.createObjectURL(file);
    setThumb(url);
    return () => {
      URL.revokeObjectURL(url);
      setThumb(null);
    };
  }, [file]);

  return (
    <li className="flex items-center gap-2 rounded-[8px] bg-white/70 px-2.5 py-1.5">
      {thumb ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={thumb}
          alt=""
          aria-hidden="true"
          className="h-8 w-8 shrink-0 rounded object-cover"
        />
      ) : (
        <MSIcon
          name={iconForType(file.type, file.name)}
          aria-hidden="true"
          className="h-4 w-4 shrink-0 text-[#5f5f5f]"
        />
      )}
      <span className="min-w-0 flex-1 truncate text-[12px] text-[#1c1c1c]" title={file.name}>
        {file.name}
      </span>
      <span className="shrink-0 text-[11px] text-[#5f5f5f]">{formatSize(file.size)}</span>
      <button
        type="button"
        onClick={onRemove}
        disabled={uploading}
        aria-label={`${S.fileRemove}: ${file.name}`}
        className={`${styles.focusable} shrink-0 rounded p-1 text-[#5c5c5c] hover:bg-black/5 disabled:opacity-40`}
      >
        <MSIcon name="close" aria-hidden="true" className="h-4 w-4" />
      </button>
    </li>
  );
}

function SendingView() {
  return (
    <div className={`${styles.stageEnter} space-y-4`}>
      <div className="flex items-start gap-2.5">
        <MSIcon name="hourglass_top" aria-hidden="true" className="mt-[2px] h-5 w-5 text-[#154273]" />
        <h3 className="text-[15px] font-semibold leading-6 text-[#101010]">{S.processing}</h3>
      </div>
      <p className="text-[13px] font-medium leading-[1.55] text-[#4a4a4a]">{S.processingBody}</p>
      <div className={`${styles.card} px-3.5 py-3`}>
        <div className={styles.track} role="presentation">
          <span className={styles.trackBar} />
        </div>
      </div>
    </div>
  );
}

function SuccessView({
  draft,
  quickTaskId,
  quickQueueFailed,
  onNavigate,
}: {
  draft: Draft | null;
  quickTaskId: string | null;
  quickQueueFailed: boolean;
  onNavigate: () => void;
}) {
  if (quickTaskId) {
    return (
      <div className={`${styles.stageEnter} space-y-4`}>
        <div className="flex items-start gap-2.5">
          <MSIcon name="task_alt" aria-hidden="true" className="mt-[2px] h-5 w-5 text-[#15603a]" />
          <h3 className="text-[15px] font-semibold leading-6 text-[#101010]">
            Tezkor topshiriq yaratildi
          </h3>
        </div>
        <p className="text-[13px] font-medium leading-[1.55] text-[#4a4a4a]">
          {quickQueueFailed
            ? "Topshiriq va audio saqlandi, ammo tahlil navbati vaqtincha ishlamayapti. Topshiriqni qayta yaratmang."
            : "Topshiriq ijrochilarga Telegram orqali yuborilmoqda. Ovoz bo'lsa, matn backgroundda aniqlanib topshiriqqa qo'shiladi."}
        </p>
        <a
          href="/tasks"
          onClick={onNavigate}
          className={`${styles.focusable} inline-flex h-10 items-center justify-center gap-1.5 rounded-[10px] bg-[#154273] px-4 text-[13px] font-semibold text-white`}
        >
          Topshiriqlarga o'tish
          <MSIcon name="arrow_forward" aria-hidden="true" className="h-4 w-4" />
        </a>
      </div>
    );
  }
  const failed = draft?.state === "failed";
  return (
    <div className={`${styles.stageEnter} space-y-4`}>
      <div className="flex items-start gap-2.5">
        <MSIcon
          name={failed ? "error" : "task_alt"}
          aria-hidden="true"
          className={`mt-[2px] h-5 w-5 ${failed ? "text-[#b3261e]" : "text-[#15603a]"}`}
        />
        <h3 className="text-[15px] font-semibold leading-6 text-[#101010]">
          {failed ? S.errorTitle : S.successTitle}
        </h3>
      </div>
      <p className="text-[13px] font-medium leading-[1.55] text-[#4a4a4a]">
        {failed ? draft?.error_message || S.errorKeep : S.successBody}
      </p>
      {draft?.title && !failed && (
        <div className={`${styles.card} px-3.5 py-3`}>
          <p className="text-[11px] font-semibold uppercase tracking-wide text-[#5f5f5f]">
            {S.draftTitle}
          </p>
          <p className="mt-1 text-[13px] font-medium text-[#1c1c1c]">{draft.title}</p>
        </div>
      )}
      <a
        href="/review"
        onClick={onNavigate}
        className={`${styles.focusable} inline-flex h-10 items-center justify-center gap-1.5 rounded-[10px] bg-[#154273] px-4 text-[13px] font-semibold text-white transition-colors hover:bg-[#123a65]`}
      >
        {S.successCta}
        <MSIcon name="arrow_forward" aria-hidden="true" className="h-4 w-4" />
      </a>
    </div>
  );
}

function ConfirmDialog({
  kind,
  onCancel,
  onConfirm,
}: {
  kind: "reset" | "exit";
  onCancel: () => void;
  onConfirm: () => void;
}) {
  return (
    <div className="absolute inset-0 z-10 flex items-center justify-center bg-white/70 px-5 backdrop-blur-sm">
      <div className={`${styles.card} w-full max-w-xs px-4 py-4`} role="alertdialog" aria-modal="true">
        <p className="text-[14px] font-semibold text-[#101010]">
          {kind === "reset" ? S.confirmResetTitle : S.confirmExitTitle}
        </p>
        <p className="mt-1.5 text-[12px] leading-[1.5] text-[#4a4a4a]">
          {kind === "reset" ? S.confirmResetBody : S.confirmExitBody}
        </p>
        <div className="mt-4 flex gap-2">
          <button
            type="button"
            onClick={onConfirm}
            className={`${styles.focusable} inline-flex h-9 flex-1 items-center justify-center rounded-[10px] bg-[#154273] px-3 text-[12px] font-semibold text-white hover:bg-[#123a65]`}
          >
            {S.confirmYes}
          </button>
          <button
            type="button"
            onClick={onCancel}
            className={`${styles.focusable} inline-flex h-9 flex-1 items-center justify-center rounded-[10px] border border-[#d9d9d9] bg-white px-3 text-[12px] font-semibold text-[#1c1c1c] hover:bg-black/5`}
          >
            {S.confirmNo}
          </button>
        </div>
      </div>
    </div>
  );
}
