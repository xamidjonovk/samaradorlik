"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { tasksApi } from "@hokimiyat/shared/api";
import type { VoiceTaskDraft } from "@hokimiyat/shared/types";
import type { CreateTaskInput } from "@hokimiyat/shared/validators/task";
import { useHasPermission } from "@/hooks/use-permissions";
import {
  MAX_RECORDING_SECONDS,
  RECORDING_WARN_SECONDS,
  RecorderService,
} from "@/vo/lib/recorder";
import { MSIcon } from "@/components/ui/ms-icon";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { CreateTaskForm } from "@/components/tasks/CreateTaskForm";
import { AssistantDock } from "@/components/assistant/AssistantDock";

// ─── Deadline normalisation ──────────────────────────────────────────────────
// The API returns a bare ISO date "YYYY-MM-DD". The datetime-local input needs
// "YYYY-MM-DDTHH:mm" in local wall-clock time. We pin 18:00 as the sensible
// end-of-day default; no timezone library required.
function normaliseBareDate(dateStr: string | null): string | undefined {
  if (!dateStr) return undefined;
  if (/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) {
    return `${dateStr}T18:00`;
  }
  // Already contains time component — pass through (shouldn't happen per spec)
  return dateStr.slice(0, 16);
}

// ─── Elapsed timer ───────────────────────────────────────────────────────────
/** Returns mm:ss for display plus the raw second count for the cap countdown. */
function useElapsed(running: boolean) {
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    if (!running) {
      setElapsed(0);
      return;
    }
    const id = setInterval(() => setElapsed((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [running]);
  const m = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const s = String(elapsed % 60).padStart(2, "0");
  return { label: `${m}:${s}`, seconds: elapsed };
}

// ─── Waveform bars ───────────────────────────────────────────────────────────
function WaveformBars({ analyser }: { analyser: AnalyserNode | null }) {
  const barCount = 20;
  const [levels, setLevels] = useState<number[]>(Array(barCount).fill(0));
  const rafRef = useRef<number>(0);

  useEffect(() => {
    if (!analyser) {
      setLevels(Array(barCount).fill(0));
      return;
    }
    const buf = new Uint8Array(analyser.frequencyBinCount);
    const tick = () => {
      analyser.getByteFrequencyData(buf);
      const step = Math.floor(buf.length / barCount);
      setLevels(
        Array.from({ length: barCount }, (_, i) => buf[i * step] / 255),
      );
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafRef.current);
  }, [analyser]);

  return (
    <div className="flex items-end justify-center gap-1 h-10">
      {levels.map((l, i) => (
        <div
          key={i}
          className="w-1.5 rounded-full bg-red-500 transition-all duration-75"
          style={{ height: `${Math.max(12, l * 40)}px`, opacity: 0.7 + l * 0.3 }}
        />
      ))}
    </div>
  );
}

// ─── Dialog state machine ────────────────────────────────────────────────────
type RecorderState = "recording" | "processing" | "error";

// ─── Main component ──────────────────────────────────────────────────────────
export function VoiceTaskButton() {
  const canCreate = useHasPermission("task:create");

  const [recorderOpen, setRecorderOpen] = useState(false);
  const [state, setState] = useState<RecorderState>("recording");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [analyser, setAnalyser] = useState<AnalyserNode | null>(null);

  // Prefilled values for CreateTaskForm after a successful draft
  const [draftValues, setDraftValues] = useState<
    Partial<CreateTaskInput> | null
  >(null);
  const [createOpen, setCreateOpen] = useState(false);

  const recorderRef = useRef<RecorderService | null>(null);
  const isRecordingRef = useRef(false);
  // handleStop is declared below but the start effect needs it as the auto-stop
  // callback — go through a ref so neither has to move.
  const handleStopRef = useRef<() => void>(() => {});

  const { label: elapsed, seconds: elapsedSeconds } = useElapsed(
    state === "recording",
  );
  const remaining = Math.max(0, MAX_RECORDING_SECONDS - elapsedSeconds);
  const nearLimit = state === "recording" && remaining <= RECORDING_WARN_SECONDS;

  // ── Cleanup helper — always safe to call ─────────────────────────────────
  const destroyRecorder = useCallback(() => {
    recorderRef.current?.destroy();
    recorderRef.current = null;
    isRecordingRef.current = false;
    setAnalyser(null);
  }, []);

  // ── Start recording when dialog opens ────────────────────────────────────
  useEffect(() => {
    if (!recorderOpen) return;

    let cancelled = false;
    setState("recording");
    setErrorMsg(null);

    const svc = new RecorderService();
    recorderRef.current = svc;

    (async () => {
      try {
        await svc.init();
        if (cancelled) { svc.destroy(); return; }
        // Auto-stop at the cap submits what was captured — same path as a
        // manual stop, so nothing recorded is lost.
        svc.start(() => handleStopRef.current());
        isRecordingRef.current = true;
        setAnalyser(svc.getAnalyser());
      } catch {
        if (cancelled) return;
        setErrorMsg("Mikrofonga ruxsat berilmadi. Brauzer sozlamalarini tekshiring.");
        setState("error");
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [recorderOpen]);

  // ── Stop + upload ─────────────────────────────────────────────────────────
  const handleStop = useCallback(async () => {
    if (!recorderRef.current || !isRecordingRef.current) return;
    isRecordingRef.current = false;
    setState("processing");
    setAnalyser(null);

    try {
      const blob = await recorderRef.current.stop();
      recorderRef.current = null;

      if (blob.size === 0) {
        throw new Error("Ovoz yozilmadi. Mikrofon ishlamoqdami?");
      }

      const res = await tasksApi.voiceDraft(blob);
      const draft = res.data as VoiceTaskDraft;

      const values: Partial<CreateTaskInput> = {
        title: draft.title,
        description: draft.description,
        priority: draft.priority,
        deadline: normaliseBareDate(draft.deadline),
      };

      setDraftValues(values);
      setRecorderOpen(false);
      setCreateOpen(true);
    } catch (err: unknown) {
      destroyRecorder();
      const msg =
        err instanceof Error && err.message
          ? err.message
          : "Ovozni tahlil qilib bo'lmadi, qaytadan urinib ko'ring";
      setErrorMsg(msg);
      setState("error");
    }
  }, [destroyRecorder]);

  // Keep the auto-stop callback pointed at the current handleStop closure.
  useEffect(() => {
    handleStopRef.current = handleStop;
  }, [handleStop]);

  // ── Cancel / close recorder dialog ───────────────────────────────────────
  const handleCloseRecorder = useCallback(() => {
    destroyRecorder();
    setRecorderOpen(false);
    setState("recording");
    setErrorMsg(null);
  }, [destroyRecorder]);

  // ── Retry (error → recording) ─────────────────────────────────────────────
  const handleRetry = useCallback(() => {
    destroyRecorder();
    setState("recording");
    setErrorMsg(null);

    const svc = new RecorderService();
    recorderRef.current = svc;

    (async () => {
      try {
        await svc.init();
        svc.start(() => handleStopRef.current());
        isRecordingRef.current = true;
        setAnalyser(svc.getAnalyser());
      } catch {
        setErrorMsg("Mikrofonga ruxsat berilmadi. Brauzer sozlamalarini tekshiring.");
        setState("error");
      }
    })();
  }, [destroyRecorder]);

  // ── Cleanup on unmount ───────────────────────────────────────────────────
  useEffect(() => {
    return () => { destroyRecorder(); };
  }, [destroyRecorder]);

  if (!canCreate) return null;

  return (
    <>
      {/* ── ＋ tugmasi — sarlavha qatorida ───────────────────────────────────
          Dashboardda tugma "Boshqaruv paneli" yozuvining YONIDA turadi,
          ilgarigi ko'rinmas o'rin o'rniga. Bosilganda o'sha `Topshiriq
          assistenti` oynasini ochadi — suzuvchi variant bilan bir xil kod,
          farqi faqat qayerda chizilishida.

          Suzuvchi doira Dashboardda ko'rsatilmaydi (`(app)/layout.tsx` da
          shart bor), aks holda bitta sahifada ikkita ＋ bo'lardi. */}
      <AssistantDock variant="inline" />

      {/* ── Eski ovoz oynasi — ataylab saqlab qolindi ────────────────────────
          Bu dialog (ovoz → /tasks/voice-draft → oldindan to'ldirilgan
          `CreateTaskForm`) hozir ochilmaydi: mikrofon tugmasi endi assistent
          oynasini ochadi, chunki uchala tugma ham bitta oqimga olib borishi
          kerak. Kod o'chirilmadi — mantiq butun, `setRecorderOpen(true)` ni
          biror tugmaga ulash kifoya, agar bu tezkor yo'l qaytadan kerak
          bo'lsa. Hech qanday tarmoq so'rovi yoki mikrofon oqimi yo'q:
          `recorderOpen` doim `false`, shu sababli effektlar ishlamaydi. */}
      {/* ── Recorder dialog ── */}
      <Dialog open={recorderOpen} onOpenChange={(open) => { if (!open) handleCloseRecorder(); }}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>Ovoz bilan topshiriq</DialogTitle>
          </DialogHeader>

          {state === "recording" && (
            <div className="flex flex-col items-center gap-5 py-4">
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
                Yozilmoqda — {elapsed}
              </div>
              <WaveformBars analyser={analyser} />
              {nearLimit ? (
                <p
                  className="text-xs text-center px-4 font-medium text-amber-600"
                  role="status"
                  aria-live="polite"
                >
                  Yozuv {remaining} soniyadan so'ng avtomatik to'xtaydi va
                  yuboriladi.
                </p>
              ) : (
                <p className="text-xs text-center text-muted-foreground px-4">
                  Topshiriqni gapiring, keyin to'xtatish tugmasini bosing.
                  <br />
                  Eng ko'pi {Math.floor(MAX_RECORDING_SECONDS / 60)} daqiqa.
                </p>
              )}
              <Button
                variant="destructive"
                onClick={handleStop}
                className="gap-2"
              >
                <MSIcon name="stop-circle" className="w-4 h-4" />
                To'xtatish va yuborish
              </Button>
            </div>
          )}

          {state === "processing" && (
            <div className="flex flex-col items-center gap-4 py-8">
              <div className="w-8 h-8 rounded-full border-2 border-primary border-t-transparent animate-spin" />
              <p className="text-sm text-muted-foreground">Aniqlanmoqda...</p>
            </div>
          )}

          {state === "error" && (
            <div className="flex flex-col items-center gap-4 py-6 text-center">
              <MSIcon name="error-outline" className="w-10 h-10 text-destructive" />
              <p className="text-sm text-destructive">
                {errorMsg ?? "Noma'lum xatolik"}
              </p>
              <div className="flex gap-2">
                <Button variant="outline" onClick={handleCloseRecorder}>
                  Yopish
                </Button>
                <Button onClick={handleRetry} className="gap-2">
                  <MSIcon name="refresh" className="w-4 h-4" />
                  Qayta urinish
                </Button>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>

      {/* ── CreateTaskForm pre-filled from voice draft ── */}
      {createOpen && draftValues && (
        <CreateTaskForm
          open={createOpen}
          onClose={() => {
            setCreateOpen(false);
            setDraftValues(null);
          }}
          initialValues={draftValues}
        />
      )}
    </>
  );
}
