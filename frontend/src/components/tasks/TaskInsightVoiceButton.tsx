"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { aiApi } from "@hokimiyat/shared/api";
import type { VoiceTaskAnswer } from "@hokimiyat/shared/types";
import { useHasPermission } from "@/hooks/use-permissions";
import {
  MAX_RECORDING_SECONDS,
  RECORDING_WARN_SECONDS,
  RecorderService,
} from "@/vo/lib/recorder";
import { speak, speechSupported, stopSpeaking } from "@/lib/speech";
import { MSIcon } from "@/components/ui/ms-icon";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";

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
          className="w-1.5 rounded-full bg-emerald-500 transition-all duration-75"
          style={{ height: `${Math.max(12, l * 40)}px`, opacity: 0.7 + l * 0.3 }}
        />
      ))}
    </div>
  );
}

// ─── Dialog state machine ────────────────────────────────────────────────────
type AskState = "recording" | "processing" | "answer" | "error";

// ─── Main component ──────────────────────────────────────────────────────────
/**
 * AI tahlil tugmasi — mikrofon tugmasi yonida turadi.
 *
 * Mikrofon topshiriq YARATADI; bu tugma esa savolga JAVOB beradi: foydalanuvchi
 * "kechikkan topshiriqlar haqida ma'lumot ber" deb so'raydi, backend uning
 * ko'lamidagi topshiriqlar kesimini LLM ga beradi, javob matni ekranda
 * ko'rsatiladi va brauzer uni ovoz bilan o'qiydi.
 */
export function TaskInsightVoiceButton() {
  const canRead = useHasPermission("task:read");

  const [open, setOpen] = useState(false);
  const [state, setState] = useState<AskState>("recording");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [analyser, setAnalyser] = useState<AnalyserNode | null>(null);
  const [result, setResult] = useState<VoiceTaskAnswer | null>(null);
  const [speaking, setSpeaking] = useState(false);

  const recorderRef = useRef<RecorderService | null>(null);
  const isRecordingRef = useRef(false);
  // Har bir start urinishiga token. init() await dan qaytganda token
  // o'zgargan bo'lsa (dialog yopildi / qayta start bosildi) — o'sha urinish
  // o'z servisini tozalab, holatga tegmasdan chiqib ketadi.
  const startTokenRef = useRef(0);
  // speak() ovozlar ro'yxatini kutadi (async). Shu orada dialog yopilsa,
  // o'qish baribir boshlanib ketardi — token bilan eskirgan chaqiruvni
  // boshlanish payida to'xtatamiz.
  const speakTokenRef = useRef(0);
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
    startTokenRef.current += 1;
    recorderRef.current?.destroy();
    recorderRef.current = null;
    isRecordingRef.current = false;
    setAnalyser(null);
  }, []);

  const startRecording = useCallback(() => {
    const token = ++startTokenRef.current;
    const svc = new RecorderService();
    recorderRef.current = svc;
    (async () => {
      try {
        await svc.init();
        if (startTokenRef.current !== token) { svc.destroy(); return; }
        // Auto-stop at the cap submits what was captured — same path as a
        // manual stop, so nothing recorded is lost.
        svc.start(() => handleStopRef.current());
        isRecordingRef.current = true;
        setAnalyser(svc.getAnalyser());
      } catch {
        if (startTokenRef.current !== token) return;
        setErrorMsg("Mikrofonga ruxsat berilmadi. Brauzer sozlamalarini tekshiring.");
        setState("error");
      }
    })();
  }, []);

  // ── Speak the answer ─────────────────────────────────────────────────────
  const speakAnswer = useCallback((text: string) => {
    const token = ++speakTokenRef.current;
    void speak(text, {
      onStart: () => {
        if (speakTokenRef.current !== token) {
          stopSpeaking();
          return;
        }
        setSpeaking(true);
      },
      onEnd: () => { if (speakTokenRef.current === token) setSpeaking(false); },
      onError: () => { if (speakTokenRef.current === token) setSpeaking(false); },
    });
  }, []);

  /** Joriy o'qishni bekor qiladi va kutayotgan speak() ni ham eskirtiradi. */
  const cancelSpeech = useCallback(() => {
    speakTokenRef.current += 1;
    stopSpeaking();
    setSpeaking(false);
  }, []);

  // ── Start recording when dialog opens ────────────────────────────────────
  useEffect(() => {
    if (!open) return;
    setState("recording");
    setErrorMsg(null);
    setResult(null);
    startRecording();
    return () => {
      // Dialog yopilganda o'qishni ham to'xtatamiz.
      cancelSpeech();
    };
  }, [open, startRecording, cancelSpeech]);

  // ── Stop + upload + answer ───────────────────────────────────────────────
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

      const res = await aiApi.voiceAsk(blob);
      const data = res.data as VoiceTaskAnswer;

      setResult(data);
      setState("answer");
      speakAnswer(data.answer);
    } catch (err: unknown) {
      destroyRecorder();
      const msg =
        err instanceof Error && err.message
          ? err.message
          : "Savolni tahlil qilib bo'lmadi, qaytadan urinib ko'ring";
      setErrorMsg(msg);
      setState("error");
    }
  }, [destroyRecorder, speakAnswer]);

  // Keep the auto-stop callback pointed at the current handleStop closure.
  useEffect(() => {
    handleStopRef.current = handleStop;
  }, [handleStop]);

  // ── Close ────────────────────────────────────────────────────────────────
  const handleClose = useCallback(() => {
    destroyRecorder();
    cancelSpeech();
    setOpen(false);
    setState("recording");
    setErrorMsg(null);
    setResult(null);
  }, [destroyRecorder, cancelSpeech]);

  // ── Ask again (answer/error → recording) ─────────────────────────────────
  const handleRetry = useCallback(() => {
    destroyRecorder();
    cancelSpeech();
    setResult(null);
    setErrorMsg(null);
    setState("recording");
    startRecording();
  }, [destroyRecorder, cancelSpeech, startRecording]);

  // ── Cleanup on unmount ───────────────────────────────────────────────────
  useEffect(() => {
    return () => {
      destroyRecorder();
      cancelSpeech();
    };
  }, [destroyRecorder, cancelSpeech]);

  if (!canRead) return null;

  return (
    <>
      {/* ── AI tahlil trigger — mikrofon yonida, ajratib turuvchi yashil palitra ── */}
      <button
        type="button"
        onClick={() => setOpen(true)}
        title="AI tahlil — topshiriqlar bo'yicha savol bering"
        className="inline-flex items-center justify-center rounded-full w-10 h-10 shrink-0 text-white shadow-[0_4px_14px_-4px_rgba(6,95,70,.45)] transition-all hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-600/60"
        style={{ background: "linear-gradient(135deg,#10A37F 0%,#065F46 100%)" }}
        aria-label="AI tahlil — topshiriqlar bo'yicha ovozli savol"
      >
        <MSIcon name="insights" className="w-5 h-5" />
      </button>

      <Dialog open={open} onOpenChange={(o) => { if (!o) handleClose(); }}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>AI tahlil — savol bering</DialogTitle>
          </DialogHeader>

          {state === "recording" && (
            <div className="flex flex-col items-center gap-5 py-4">
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
                Tinglanmoqda — {elapsed}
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
                  Topshiriqlar haqida savol bering, masalan: &laquo;Menga
                  kechikkan topshiriqlar haqida ma&apos;lumot ber&raquo;.
                </p>
              )}
              <Button onClick={handleStop} className="gap-2">
                <MSIcon name="stop-circle" className="w-4 h-4" />
                To&apos;xtatish va so&apos;rash
              </Button>
            </div>
          )}

          {state === "processing" && (
            <div className="flex flex-col items-center gap-4 py-8">
              <div className="w-8 h-8 rounded-full border-2 border-emerald-600 border-t-transparent animate-spin" />
              <p className="text-sm text-muted-foreground">Tahlil qilinmoqda...</p>
            </div>
          )}

          {state === "answer" && result && (
            <div className="flex flex-col gap-4 py-2">
              <div className="text-xs text-muted-foreground">
                <span className="font-medium">Savolingiz:</span> {result.transcript}
              </div>

              <div className="rounded-xl bg-muted/60 p-3 text-sm leading-relaxed whitespace-pre-wrap">
                {result.answer}
              </div>

              {speaking && (
                <div
                  className="flex items-center gap-2 text-xs text-emerald-700 dark:text-emerald-400"
                  role="status"
                  aria-live="polite"
                >
                  <MSIcon name="volume-up" className="w-4 h-4 animate-pulse" />
                  O&apos;qilmoqda...
                </div>
              )}
              {!speechSupported() && (
                <p className="text-xs text-amber-600">
                  Brauzeringiz ovozli o&apos;qishni qo&apos;llamaydi — javob
                  matn ko&apos;rinishida.
                </p>
              )}

              <div className="flex flex-wrap gap-2">
                {speaking ? (
                  <Button
                    variant="outline"
                    onClick={cancelSpeech}
                    className="gap-2"
                  >
                    <MSIcon name="volume-off" className="w-4 h-4" />
                    To&apos;xtatish
                  </Button>
                ) : (
                  <Button
                    variant="outline"
                    onClick={() => speakAnswer(result.answer)}
                    className="gap-2"
                    disabled={!speechSupported()}
                  >
                    <MSIcon name="volume-up" className="w-4 h-4" />
                    Qayta eshitish
                  </Button>
                )}
                <Button onClick={handleRetry} className="gap-2">
                  <MSIcon name="mic" className="w-4 h-4" />
                  Yangi savol
                </Button>
              </div>
            </div>
          )}

          {state === "error" && (
            <div className="flex flex-col items-center gap-4 py-6 text-center">
              <MSIcon name="error-outline" className="w-10 h-10 text-destructive" />
              <p className="text-sm text-destructive">
                {errorMsg ?? "Noma'lum xatolik"}
              </p>
              <div className="flex gap-2">
                <Button variant="outline" onClick={handleClose}>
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
    </>
  );
}
