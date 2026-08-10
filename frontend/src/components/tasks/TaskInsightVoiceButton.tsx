"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { notificationsApi, voiceApi } from "@hokimiyat/shared/api";
import type {
  VoiceAskAnswer,
  VoiceStatus,
  VoiceSummary,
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
  const [muted, setMuted] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [analyser, setAnalyser] = useState<AnalyserNode | null>(null);
  const [question, setQuestion] = useState<string | null>(null);
  const [answer, setAnswer] = useState<string | null>(null);
  const [messageDraft, setMessageDraft] = useState<VoiceAskAnswer["message_draft"]>(null);
  const [sending, setSending] = useState(false);

  const recorderRef = useRef<PCMRecorder | null>(null);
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
    recorderRef.current = rec;
    try {
      await rec.init();
    } catch {
      recorderRef.current = null;
      setErrorMsg(
        "Mikrofonga ruxsat berilmadi. Brauzer sozlamalarida mikrofonni yoqing.",
      );
      setState("idle");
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
      const data = res.data as VoiceAskAnswer;
      setQuestion(data.question);
      setAnswer(data.answer);
      setMessageDraft(data.message_draft ?? null);
      play(data.audio_b64, data.answer);
      if (data.navigation) router.push(data.navigation.url);
    } catch (err: unknown) {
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

  // ── Holat xulosasini eshitish ────────────────────────────────────────────
  const speakSummary = useCallback(async () => {
    setErrorMsg(null);
    setState("thinking");
    try {
      const res = await voiceApi.summary();
      const data = res.data as VoiceSummary;
      setQuestion(null);
      setAnswer(data.text);
      play(data.audio_b64, data.text);
    } catch {
      setErrorMsg("Xulosani olishda xatolik.");
      setState("idle");
    }
  }, [play]);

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
      teardownRecorder();
      // Audio navbat moduli global: dashboardga o'tganda komponent unmount
      // bo'ladi, lekin foydalanuvchi so'ragan javob sahifa almashgandan keyin
      // ham oxirigacha eshitilishi kerak.
    };
  }, [teardownRecorder]);

  if (!canRead || !status?.enabled) return null;

  const busy = state === "thinking";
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
    <div className="relative inline-flex">
      {/* ── AI tahlil trigger — mikrofon yonida, ajratib turuvchi yashil palitra ── */}
      <button
        type="button"
        onClick={toggleMic}
        disabled={busy}
        title={state === "recording" ? "Savolni yuborish" : "AI tahlil — savol bering"}
        className="inline-flex items-center justify-center rounded-full w-10 h-10 shrink-0 text-white shadow-[0_4px_14px_-4px_rgba(20,66,144,.45)] transition-all hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1E5590]/60"
        style={{ background: "linear-gradient(135deg,#1E5590 0%,#0D2E51 100%)" }}
        aria-label="AI tahlil — topshiriqlar bo'yicha ovozli savol"
      >
        <MSIcon name={state === "recording" ? "stop" : "mic"} className="w-5 h-5" />
      </button>

      {(state !== "idle" || answer || errorMsg || messageDraft) && (
        <div className="absolute right-0 top-12 z-50 w-[min(24rem,calc(100vw-2rem))] rounded-2xl border bg-background p-4 shadow-xl">
            <div className="flex items-center justify-between gap-2">
              <span>AI tahlil</span>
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
            </div>

          <div className="flex flex-col items-center gap-4 py-2">
            {/* Mikrofon tugmasi — bosib gapiring, yana bosing */}
            <button
              type="button"
              onClick={toggleMic}
              disabled={busy}
              className={[
                "inline-flex items-center justify-center rounded-full w-20 h-20 text-white transition-all",
                "focus-visible:outline-none focus-visible:ring-4 focus-visible:ring-[#1E5590]/40",
                state === "recording"
                  ? "bg-red-600 animate-pulse"
                  : "bg-gradient-to-br from-[#1E5590] to-[#0D2E51]",
                busy ? "opacity-60 cursor-not-allowed" : "hover:brightness-110",
              ].join(" ")}
              aria-label={state === "recording" ? "To'xtatish" : "Gapirish"}
            >
              <MSIcon
                name={state === "recording" ? "stop" : "mic"}
                className="w-9 h-9"
              />
            </button>

            {state === "recording" && (
              <>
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
              </>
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

            {state === "idle" && !answer && !errorMsg && (
              <p className="text-xs text-center text-muted-foreground px-4">
                Tugmani bosing va so&apos;rang, masalan: &laquo;Menga kechikkan
                topshiriqlar haqida ma&apos;lumot ber&raquo;. Eng ko&apos;pi{" "}
                {MAX_RECORD_SECONDS} soniya.
              </p>
            )}

            {errorMsg && (
              <p className="text-xs text-center text-destructive px-4" role="alert">
                {errorMsg}
              </p>
            )}

            {question && (
              <div className="w-full text-xs text-muted-foreground">
                <span className="font-medium">Savolingiz:</span> {question}
              </div>
            )}

            {answer && (
              <div className="w-full rounded-xl bg-muted/60 p-3 text-sm leading-relaxed whitespace-pre-wrap">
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

            <Button
              variant="outline"
              size="sm"
              onClick={speakSummary}
              disabled={busy || state === "recording"}
              className="gap-2"
            >
              <MSIcon name="summarize" className="w-4 h-4" />
              Holat xulosasi
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
