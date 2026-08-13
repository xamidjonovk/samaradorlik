"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { notificationsApi, voiceApi } from "@hokimiyat/shared/api";
import type {
  VoiceAskAnswer,
  VoiceStatus,
} from "@hokimiyat/shared/types";
import { useHasPermission } from "@/hooks/use-permissions";
import { MAX_RECORD_MS, PCMRecorder } from "@/lib/pcmRecorder";
import { enqueueOggBase64, stopAllAudio } from "@/lib/voiceAudio";
import { MSIcon } from "@/components/ui/ms-icon";
import { Button } from "@/components/ui/button";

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
      const step = Math.max(1, Math.floor(buf.length / barCount));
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
          className="w-1.5 rounded-full bg-[#1E5590] transition-all duration-75"
          style={{ height: `${Math.max(12, l * 40)}px`, opacity: 0.7 + l * 0.3 }}
        />
      ))}
    </div>
  );
}

// ─── Elapsed timer ───────────────────────────────────────────────────────────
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

// ─── Voice state machine ─────────────────────────────────────────────────────
type VoiceState = "idle" | "recording" | "thinking" | "speaking";

const MAX_RECORD_SECONDS = Math.floor(MAX_RECORD_MS / 1000);

/**
 * AI tahlil tugmasi — dashboarddagi mikrofon tugmasi yonida.
 *
 * Mikrofon topshiriq YARATADI; bu tugma esa savol-javob qiladi:
 * mikrofon → LPCM → server (Yandex SpeechKit STT → YandexGPT → SpeechKit TTS)
 * → OggOpus → brauzerda ijro. Kalitlar faqat serverda; brauzer ularni ko'rmaydi.
 */
export function TaskInsightVoiceButton() {
  const canRead = useHasPermission("task:read");
  const router = useRouter();

  // Provayder sozlanmagan bo'lsa tugma umuman ko'rsatilmaydi.
  const { data: status } = useQuery({
    queryKey: ["voice", "status"],
    queryFn: () => voiceApi.status().then((r) => r.data as VoiceStatus),
    enabled: canRead,
    staleTime: 5 * 60_000,
  });

  const [state, setState] = useState<VoiceState>("idle");
  const [open, setOpen] = useState(false);
  const [textQuestion, setTextQuestion] = useState("");
  const [muted, setMuted] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [analyser, setAnalyser] = useState<AnalyserNode | null>(null);
  const [question, setQuestion] = useState<string | null>(null);
  const [answer, setAnswer] = useState<string | null>(null);
  const [messageDraft, setMessageDraft] = useState<VoiceAskAnswer["message_draft"]>(null);
  const [sending, setSending] = useState(false);

  const recorderRef = useRef<PCMRecorder | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const recorderTokenRef = useRef(0);
  const requestTokenRef = useRef(0);
  const autoStopRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  // stopAndAsk quyida e'lon qilinadi, avto-stop taymeri esa undan oldin
  // kerak — ref orqali o'tkazamiz.
  const stopRef = useRef<() => void>(() => {});

  const { label: elapsed, seconds } = useElapsed(state === "recording");
  const remaining = Math.max(0, MAX_RECORD_SECONDS - seconds);

  const clearAutoStop = useCallback(() => {
    if (autoStopRef.current) {
      clearTimeout(autoStopRef.current);
      autoStopRef.current = null;
    }
  }, []);

  const teardownRecorder = useCallback(() => {
    recorderTokenRef.current += 1;
    clearAutoStop();
    recorderRef.current?.destroy();
    recorderRef.current = null;
    setAnalyser(null);
  }, [clearAutoStop]);

  // ── Javobni ijro qilish ──────────────────────────────────────────────────
  const play = useCallback(
    (b64: string | null, text: string) => {
      if (muted) {
        setState("idle");
        return;
      }
      setState("speaking");
      // O'zining ustidan gapirmasligi uchun avvalgi ijro to'xtatiladi.
      stopAllAudio();
      const speakFallback = () => {
        if (typeof window !== "undefined" && "speechSynthesis" in window) {
          window.speechSynthesis.cancel();
          const utterance = new SpeechSynthesisUtterance(text);
          utterance.lang = "uz-UZ";
          utterance.rate = 0.95;
          utterance.onend = utterance.onerror = () => setState("idle");
          window.speechSynthesis.speak(utterance);
          return;
        }
        setState("idle");
      };
      if (b64) {
        // Ogg dekodlanmasa yoki autoplay bloklansa ham, matn albatta o'qiladi.
        enqueueOggBase64(b64, () => setState("idle"), speakFallback);
        return;
      }
      // SpeechKit vaqtincha audio qaytarmasa ham foydalanuvchi jim qolmaydi.
      // Bu Yandex ovozining o'rnini emas, faqat ishonchli browser fallbackini beradi.
      speakFallback();
    },
    [muted],
  );

  // ── Yozishni boshlash ────────────────────────────────────────────────────
  const startRecording = useCallback(async () => {
    setErrorMsg(null);
    setQuestion(null);
    setAnswer(null);
    setMessageDraft(null);
    stopAllAudio();

    const rec = new PCMRecorder();
    const recorderToken = ++recorderTokenRef.current;
    recorderRef.current = rec;
    try {
      await rec.init();
    } catch {
      if (recorderToken !== recorderTokenRef.current) return;
      recorderRef.current = null;
      setErrorMsg(
        "Mikrofonga ruxsat berilmadi. Brauzer sozlamalarida mikrofonni yoqing.",
      );
      setState("idle");
      return;
    }
    if (recorderToken !== recorderTokenRef.current || recorderRef.current !== rec) {
      rec.destroy();
      return;
    }
    rec.start();
    setAnalyser(rec.getAnalyser());
    setState("recording");
    // SpeechKit v1 recognize ~30s da uziladi — qattiq avto-stop.
    autoStopRef.current = setTimeout(() => stopRef.current(), MAX_RECORD_MS);
  }, []);

  // ── To'xtatish + so'rov ──────────────────────────────────────────────────
  const stopAndAsk = useCallback(async () => {
    const rec = recorderRef.current;
    if (!rec) return;
    clearAutoStop();
    recorderRef.current = null;
    setAnalyser(null);
    setState("thinking");
    const requestToken = ++requestTokenRef.current;

    let pcm: ArrayBuffer;
    let sr: number;
    try {
      sr = rec.sampleRate();
      pcm = rec.stop();
    } catch {
      setErrorMsg("Ovoz yozilmadi. Mikrofonni tekshiring.");
      setState("idle");
      return;
    }

    try {
      const res = await voiceApi.ask(pcm, sr);
      if (requestToken !== requestTokenRef.current) return;
      const data = res.data as VoiceAskAnswer;
      setQuestion(data.question);
      setAnswer(data.answer);
      setMessageDraft(data.message_draft ?? null);
      play(data.audio_b64, data.answer);
      if (data.navigation) router.push(data.navigation.url);
    } catch (err: unknown) {
      if (requestToken !== requestTokenRef.current) return;
      const detail =
        (err as { response?: { status?: number; data?: { detail?: string } } })
          ?.response;
      if (detail?.status === 400) {
        setErrorMsg("Juda qisqa gapirdingiz. Qaytadan urinib ko'ring.");
      } else if (detail?.status === 422) {
        setErrorMsg("Nutq aniqlanmadi. Balandroq va aniqroq gapiring.");
      } else {
        setErrorMsg("Javob olishda xatolik. Birozdan so'ng urinib ko'ring.");
      }
      setState("idle");
    }
  }, [clearAutoStop, play, router]);

  useEffect(() => {
    stopRef.current = () => void stopAndAsk();
  }, [stopAndAsk]);

  // ── Mikrofon tugmasi: bosish — boshlash, yana bosish — to'xtatish ────────
  const toggleMic = useCallback(() => {
    if (state === "recording") {
      void stopAndAsk();
    } else if (state === "idle") {
      void startRecording();
    }
  }, [state, stopAndAsk, startRecording]);

  const askText = useCallback(async () => {
    const text = textQuestion.trim();
    if (!text || state !== "idle") return;
    setTextQuestion("");
    setErrorMsg(null);
    setQuestion(text);
    setAnswer(null);
    setMessageDraft(null);
    setState("thinking");
    const requestToken = ++requestTokenRef.current;
    stopAllAudio();
    try {
      const res = await voiceApi.askText(text);
      if (requestToken !== requestTokenRef.current) return;
      const data = res.data as VoiceAskAnswer;
      setQuestion(data.question);
      setAnswer(data.answer);
      setMessageDraft(data.message_draft ?? null);
      setState("idle");
      if (data.navigation) router.push(data.navigation.url);
    } catch {
      if (requestToken !== requestTokenRef.current) return;
      setErrorMsg("Javob olishda xatolik. Birozdan so'ng urinib ko'ring.");
      setState("idle");
    }
  }, [router, state, textQuestion]);

  const closePanel = useCallback(() => {
    requestTokenRef.current += 1;
    teardownRecorder();
    stopAllAudio();
    setState("idle");
    setOpen(false);
  }, [teardownRecorder]);

  // ── Yopish / tozalash ────────────────────────────────────────────────────
  const toggleMute = useCallback(() => {
    setMuted((m) => {
      if (!m) {
        stopAllAudio();
        setState((s) => (s === "speaking" ? "idle" : s));
      }
      return !m;
    });
  }, []);

  useEffect(() => {
    return () => {
      requestTokenRef.current += 1;
      teardownRecorder();
      // Audio navbat moduli global: dashboardga o'tganda komponent unmount
      // bo'ladi, lekin foydalanuvchi so'ragan javob sahifa almashgandan keyin
      // ham oxirigacha eshitilishi kerak.
    };
  }, [teardownRecorder]);

  useEffect(() => {
    if (!open) return;
    const dismiss = (event: PointerEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) closePanel();
    };
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") closePanel();
    };
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, [closePanel, open]);

  if (!canRead || !status?.enabled) return null;

  const sendMessage = async () => {
    if (!messageDraft || sending) return;
    setSending(true);
    setErrorMsg(null);
    try {
      await notificationsApi.manualSend({
        title: messageDraft.title,
        body: messageDraft.body,
        user_ids: messageDraft.user_ids,
      });
      setMessageDraft(null);
      setAnswer("Xabar Telegram va ilova bildirishnomasi orqali yuborildi.");
    } catch {
      setErrorMsg("Xabar yuborilmadi. Ruxsat yoki qabul qiluvchilarni tekshiring.");
    } finally {
      setSending(false);
    }
  };

  return (
    <div ref={containerRef} className="relative inline-flex">
      {/* AI assistant launcher. Recording starts only from the open composer. */}
      <button
        type="button"
        onClick={() => (open ? closePanel() : setOpen(true))}
        title="AI yordamchi"
        className="relative inline-flex items-center justify-center rounded-full w-10 h-10 shrink-0 text-white shadow-[0_4px_14px_-4px_rgba(20,66,144,.45)] transition-all hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1E5590]/60"
        style={{ background: "linear-gradient(135deg,#1E5590 0%,#0D2E51 100%)" }}
        aria-label="AI yordamchini ochish"
        aria-expanded={open}
      >
        <span className="relative inline-flex h-6 w-6 items-center justify-center rounded-md border border-white/80 text-[10px] font-extrabold leading-none">
          AI
        </span>
      </button>

      {open && (
        <div className="absolute right-0 top-14 z-50 flex max-h-[min(36rem,calc(100vh-8rem))] w-[min(23rem,calc(100vw-2rem))] flex-col overflow-hidden rounded-2xl border border-border/80 bg-background shadow-[0_20px_55px_-18px_rgba(13,46,81,.38)] ring-1 ring-black/[0.03] dark:ring-white/[0.04]">
          <div className="flex items-center justify-between gap-2 border-b px-4 py-3">
            <div className="flex min-w-0 items-center gap-2">
              <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-[#154273] text-white">
                <span className="relative inline-flex h-5 w-5 items-center justify-center rounded border border-white/80 text-[9px] font-extrabold">
                  AI
                </span>
              </span>
              <div className="min-w-0">
                <p className="text-sm font-semibold">AI yordamchi</p>
                <p className="truncate text-[11px] text-muted-foreground">Matn yoki ovoz bilan savol bering</p>
              </div>
            </div>
            <div className="flex items-center justify-between gap-2">
              <button
                type="button"
                onClick={toggleMute}
                className="inline-flex items-center gap-1 text-xs font-normal text-muted-foreground hover:text-foreground"
                aria-label={muted ? "Ovozni yoqish" : "Ovozni o'chirish"}
                aria-pressed={muted}
              >
                <MSIcon
                  name={muted ? "volume-off" : "volume-up"}
                  className="w-4 h-4"
                />
                {muted ? "Ovoz o'chiq" : "Ovoz yoniq"}
              </button>
              <button
                type="button"
                onClick={closePanel}
                className="inline-flex h-8 w-8 items-center justify-center rounded-full text-muted-foreground hover:bg-muted hover:text-foreground"
                aria-label="AI yordamchini yopish"
              >
                <MSIcon name="close" className="h-4 w-4" />
              </button>
            </div>
          </div>

          <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4">
            {state === "recording" && (
              <div className="rounded-xl bg-red-50 p-3 dark:bg-red-950/20">
                <div className="text-sm text-muted-foreground">
                  Tinglanmoqda — {elapsed}
                </div>
                <WaveformBars analyser={analyser} />
                <p
                  className={[
                    "text-xs text-center px-4",
                    remaining <= 5 ? "text-amber-600 font-medium" : "text-muted-foreground",
                  ].join(" ")}
                  role="status"
                  aria-live="polite"
                >
                  {remaining <= 5
                    ? `${remaining} soniyadan so'ng avtomatik yuboriladi.`
                    : "Savolingizni ayting, keyin tugmani yana bosing."}
                </p>
              </div>
            )}

            {state === "thinking" && (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <span className="w-4 h-4 rounded-full border-2 border-[#1E5590] border-t-transparent animate-spin" />
                Tahlil qilinmoqda...
              </div>
            )}

            {state === "speaking" && (
              <div
                className="flex items-center gap-2 text-sm text-[#1E5590] dark:text-[#7EA8D6]"
                role="status"
                aria-live="polite"
              >
                <MSIcon name="graphic-eq" className="w-4 h-4 animate-pulse" />
                Javob o&apos;qilmoqda...
              </div>
            )}

            {errorMsg && (
              <p className="text-xs text-center text-destructive px-4" role="alert">
                {errorMsg}
              </p>
            )}

            {question && (
              <div className="ml-auto max-w-[88%] rounded-2xl rounded-br-md bg-[#154273] px-3 py-2 text-sm leading-relaxed text-white">
                {question}
              </div>
            )}

            {answer && (
              <div className="mr-auto max-w-[92%] rounded-2xl rounded-bl-md bg-muted/70 p-3 text-sm leading-relaxed whitespace-pre-wrap">
                {answer}
              </div>
            )}

            {messageDraft && (
              <div className="w-full rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm dark:bg-amber-950/20">
                <p className="font-semibold">Telegram xabari tasdiqlashni kutmoqda</p>
                <p className="mt-1 text-xs text-muted-foreground">{messageDraft.recipients.join(", ")}</p>
                <p className="mt-2 font-medium">{messageDraft.title}</p>
                <p className="mt-1 whitespace-pre-wrap">{messageDraft.body}</p>
                <div className="mt-3 flex gap-2">
                  <Button size="sm" onClick={sendMessage} disabled={sending}>{sending ? "Yuborilmoqda..." : "Jo'natish"}</Button>
                  <Button size="sm" variant="outline" onClick={() => setMessageDraft(null)}>Bekor qilish</Button>
                </div>
              </div>
            )}

          </div>

          <div className="border-t bg-background p-3">
            <form
              className="flex items-end gap-2 rounded-2xl border bg-muted/30 p-1.5 focus-within:border-[#1E5590]/60 focus-within:ring-2 focus-within:ring-[#1E5590]/10"
              onSubmit={(event) => {
                event.preventDefault();
                void askText();
              }}
            >
              <textarea
                rows={1}
                value={textQuestion}
                onChange={(event) => setTextQuestion(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    void askText();
                  }
                }}
                disabled={state !== "idle"}
                placeholder={state === "recording" ? "Ovoz yozilmoqda..." : "Savolingizni yozing..."}
                aria-label="AI yordamchiga savol"
                className="max-h-28 min-h-9 flex-1 resize-none bg-transparent px-2 py-2 text-sm outline-none placeholder:text-muted-foreground disabled:opacity-60"
              />
              <button
                type="button"
                onClick={toggleMic}
                disabled={state === "thinking" || state === "speaking"}
                className={[
                  "inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-white transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1E5590]/50",
                  state === "recording" ? "animate-pulse bg-red-600" : "bg-[#154273] hover:bg-[#1E5590]",
                ].join(" ")}
                aria-label={state === "recording" ? "Ovozli savolni yuborish" : "Ovozli savol yozish"}
              >
                <MSIcon name={state === "recording" ? "stop" : "mic"} className="h-4 w-4" />
              </button>
              <button
                type="submit"
                disabled={state !== "idle" || !textQuestion.trim()}
                className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#154273] text-white transition-colors hover:bg-[#1E5590] disabled:cursor-not-allowed disabled:opacity-40"
                aria-label="Matnli savolni yuborish"
              >
                <MSIcon name="arrow_upward" className="h-4 w-4" />
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
