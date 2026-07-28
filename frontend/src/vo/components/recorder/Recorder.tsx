"use client";

import { useEffect, useRef, useCallback, useState } from "react";
import { Mic, FileText } from "lucide-react";
import { RecordButton } from "./RecordButton";
import { AudioWaveform } from "./AudioWaveform";
import { RecordingTimer } from "./RecordingTimer";
import { ModeToggle } from "./ModeToggle";
import { FileUploadButton } from "./FileUploadButton";
import { DocumentUpload } from "@vo/components/document/DocumentUpload";
import { SummaryCard } from "@vo/components/results/SummaryCard";
import { EmptyState } from "@vo/components/results/EmptyState";
import { useRecorderStore } from "@vo/lib/stores/recorderStore";
import { RecorderService } from "@vo/lib/recorder";
import {
  createAudioSession,
  createDocumentSession,
  UploadTimeoutError,
} from "@vo/lib/api";
import type { Session } from "@vo/lib/types";

type InputMode = "audio" | "document";

/** Announce status changes to screen reader */
function announce(message: string) {
  const el = document.getElementById("announcer");
  if (el) el.textContent = message;
}

export function Recorder() {
  const {
    state,
    mode,
    elapsedSeconds,
    recordingId,
    errorMessage,
    setState,
    setMode,
    setElapsed,
    setRecordingId,
    setError,
    setBackground,
    reset,
  } = useRecorderStore();

  const recorderRef = useRef<RecorderService | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);

  const [inputMode, setInputMode] = useState<InputMode>("audio");
  const [session, setSession] = useState<Session | null>(null);

  const isRecording = state === "recording";
  const isPaused = state === "paused";
  const isActive = isRecording || isPaused;
  const showResults = ["processing", "done", "error", "background"].includes(state);
  const showUploadProgress = state === "uploading";

  // Spacebar shortcut: toggle record/stop (audio mode only, not in input fields)
  useEffect(() => {
    function handleKey(e: KeyboardEvent) {
      if (inputMode !== "audio") return;
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.code === "Space") {
        e.preventDefault();
        if (state === "idle") {
          handleStart();
        } else if (state === "recording" || state === "paused") {
          handleStop();
        }
      }
    }
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state, inputMode]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      recorderRef.current?.destroy();
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, []);

  // Timer tick
  function startTimer() {
    if (timerRef.current) clearInterval(timerRef.current);
    timerRef.current = setInterval(() => {
      useRecorderStore.setState((s) => ({ elapsedSeconds: s.elapsedSeconds + 1 }));
    }, 1000);
  }

  function stopTimer() {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }

  const handleStart = useCallback(async () => {
    try {
      const service = new RecorderService();
      await service.init();
      service.start();
      recorderRef.current = service;
      analyserRef.current = service.getAnalyser();
      setState("recording");
      setElapsed(0);
      startTimer();
      announce("Yozish boshlandi");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Mikrofon ruxsati rad etildi";
      setError(msg);
      announce(`Xatolik: ${msg}`);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [setState, setElapsed, setError]);

  const handlePause = useCallback(() => {
    recorderRef.current?.pause();
    setState("paused");
    stopTimer();
    announce("Yozish pauza qilindi");
  }, [setState]);

  const handleResume = useCallback(() => {
    recorderRef.current?.resume();
    setState("recording");
    startTimer();
    announce("Yozish davom ettirildi");
  }, [setState]);

  const handleStop = useCallback(async () => {
    stopTimer();
    if (!recorderRef.current) return;

    try {
      const blob = await recorderRef.current.stop();
      analyserRef.current = null;
      setState("uploading");
      announce("Audio yuklanmoqda...");

      const filename = `yozuv-${Date.now()}.webm`;
      setState("processing");
      announce("Audio yuborildi, ishlov berilmoqda...");
      const result = await createAudioSession(blob, filename);
      setRecordingId(result.id);
      setSession(result);
      setState("done");
      announce("Barcha topshiriqlar tayyor!");
    } catch (err) {
      // Client-side timeout / network drop → server is likely still processing.
      // Show an optimistic background notice instead of a hard error (mobile parity).
      if (err instanceof UploadTimeoutError) {
        setBackground();
        announce("Yozuv fonda ishlanmoqda. Tarixdan tekshiring.");
        return;
      }
      const msg = err instanceof Error ? err.message : "Yozish xatoligi";
      setError(msg);
      announce(`Xatolik: ${msg}`);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [setState, setError, setBackground, setRecordingId]);

  async function handleFileUpload(file: File) {
    setState("uploading");
    announce("Fayl yuklanmoqda...");
    try {
      setState("processing");
      announce("Fayl yuborildi, ishlov berilmoqda...");
      const result = await createAudioSession(file, file.name);
      setRecordingId(result.id);
      setSession(result);
      setState("done");
      announce("Barcha topshiriqlar tayyor!");
    } catch (err) {
      if (err instanceof UploadTimeoutError) {
        setBackground();
        announce("Fayl fonda ishlanmoqda. Tarixdan tekshiring.");
        return;
      }
      const msg = err instanceof Error ? err.message : "Yuklash xatoligi";
      setError(msg);
      announce(`Xatolik: ${msg}`);
    }
  }

  async function handleDocumentUpload(file: File) {
    setState("uploading");
    announce("PDF hujjat yuklanmoqda...");
    try {
      setState("processing");
      announce("Hujjat yuborildi, tahlil qilinmoqda...");
      const result = await createDocumentSession(file);
      setRecordingId(result.id);
      setSession(result);
      setState("done");
      announce("Barcha topshiriqlar tayyor!");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Hujjat yuklash xatoligi";
      setError(msg);
      announce(`Xatolik: ${msg}`);
    }
  }

  return (
    <div className="w-full max-w-2xl mx-auto space-y-8">
      {/* Input UI — hidden while processing/done */}
      {!showResults && (
        <div className="space-y-8">
          {/* Input mode tabs — only when idle (not while uploading/recording) */}
          {state === "idle" && (
            <div
              role="tablist"
              aria-label="Kirish turi"
              className="inline-flex items-center mx-auto gap-1 p-1 rounded-xl bg-zinc-100 dark:bg-zinc-900 border border-border w-full sm:w-auto sm:mx-auto"
            >
              {(
                [
                  { id: "audio" as const, icon: Mic, label: "Ovoz yozuvi" },
                  { id: "document" as const, icon: FileText, label: "PDF hujjat" },
                ]
              ).map(({ id, icon: Icon, label }) => {
                const isActiveTab = inputMode === id;
                return (
                  <button
                    key={id}
                    role="tab"
                    aria-selected={isActiveTab}
                    onClick={() => setInputMode(id)}
                    className={[
                      "flex-1 sm:flex-initial inline-flex items-center justify-center gap-2 px-4 py-2.5 min-h-[44px] rounded-lg text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-800",
                      isActiveTab
                        ? "bg-white dark:bg-zinc-800 text-primary-700 dark:text-primary-300 shadow-sm"
                        : "text-muted-foreground hover:text-foreground",
                    ].join(" ")}
                  >
                    <Icon className="h-4 w-4" aria-hidden="true" />
                    {label}
                  </button>
                );
              })}
            </div>
          )}

          {/* AUDIO MODE */}
          {inputMode === "audio" && (
            <>
              {isActive && (
                <RecordingTimer seconds={elapsedSeconds} isPaused={isPaused} />
              )}

              <div className="flex justify-center">
                <RecordButton
                  state={state}
                  onStart={handleStart}
                  onStop={handleStop}
                  onPause={handlePause}
                  onResume={handleResume}
                />
              </div>

              {isActive && (
                <div className="bg-primary-50 dark:bg-zinc-900 rounded-2xl p-4">
                  <AudioWaveform
                    analyser={analyserRef.current}
                    isActive={isActive}
                    isPaused={isPaused}
                  />
                </div>
              )}

              {state === "idle" && (
                <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
                  <ModeToggle mode={mode} onChange={setMode} />
                  <div className="hidden sm:block w-px h-6 bg-border" aria-hidden="true" />
                  <FileUploadButton onFile={handleFileUpload} />
                </div>
              )}
            </>
          )}

          {/* DOCUMENT MODE */}
          {inputMode === "document" && state === "idle" && (
            <DocumentUpload onUpload={handleDocumentUpload} />
          )}

          {/* Upload progress indicator */}
          {showUploadProgress && (
            <div className="text-center py-4">
              <div className="inline-flex items-center gap-3 px-6 py-3 bg-primary-50 dark:bg-primary-950 rounded-xl border border-primary-200 dark:border-primary-800">
                <svg
                  className="h-5 w-5 animate-spin text-primary-600"
                  fill="none"
                  viewBox="0 0 24 24"
                  aria-hidden="true"
                >
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                <span className="text-sm font-medium text-primary-700 dark:text-primary-300">
                  {inputMode === "document" ? "Hujjat yuklanmoqda..." : "Audio yuklanmoqda..."}
                </span>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Processing / Results */}
      {(showResults || state === "processing") && (
        <div className="space-y-8">
          {/* Back button */}
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-semibold">Natijalar</h2>
            <button
              onClick={() => {
                reset();
                setSession(null);
              }}
              className="text-sm text-muted-foreground hover:text-foreground transition-colors px-3 py-2.5 min-h-[44px] rounded-lg hover:bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-800 inline-flex items-center"
            >
              Yangi yozuv
            </button>
          </div>

          {/* Processing spinner */}
          {state === "processing" && (
            <div className="text-center py-6">
              <div className="inline-flex items-center gap-3 px-6 py-3 bg-primary-50 dark:bg-primary-950 rounded-xl border border-primary-200 dark:border-primary-800">
                <svg
                  className="h-5 w-5 animate-spin text-primary-600"
                  fill="none"
                  viewBox="0 0 24 24"
                  aria-hidden="true"
                >
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                <span className="text-sm font-medium text-primary-700 dark:text-primary-300">
                  AI tahlil qilmoqda...
                </span>
              </div>
            </div>
          )}

          {/* Results — shown once done */}
          {state === "done" && session && (
            <div className="space-y-6" aria-live="polite">
              {session.summary && (
                <SummaryCard summary={session.summary} />
              )}

              {session.tasks.length > 0 ? (
                <div className="space-y-4">
                  <h3 className="text-lg font-semibold">
                    Topshiriqlar{" "}
                    <span className="text-sm font-normal text-muted-foreground">
                      ({session.tasks.length} ta)
                    </span>
                  </h3>
                  <div className="space-y-3">
                    {session.tasks.map((task) => (
                      <div
                        key={task.id}
                        className="border border-border rounded-xl p-4 bg-white dark:bg-zinc-900 space-y-2"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <p className="font-medium text-sm leading-snug">{task.title}</p>
                          <span className={`shrink-0 text-[10px] px-2 py-0.5 rounded-full font-bold ${
                            task.priority === "high" ? "bg-red-100 text-red-700" :
                            task.priority === "medium" ? "bg-amber-100 text-amber-700" :
                            "bg-emerald-100 text-emerald-700"
                          }`}>
                            {task.priority === "high" ? "Yuqori" : task.priority === "medium" ? "O'rta" : "Past"}
                          </span>
                        </div>
                        {task.description && (
                          <p className="text-xs text-muted-foreground">{task.description}</p>
                        )}
                        <p className="text-xs text-slate-400">Mas&apos;ul: {task.assignee_name}</p>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <EmptyState
                  title="Topshiriqlar topilmadi"
                  description="Bu yozuvda hech qanday topshiriq aniqlanmadi."
                />
              )}

              {/* Transcript expandable */}
              {session.transcript && (
                <details className="border border-border rounded-xl overflow-hidden group">
                  <summary className="px-6 py-4 cursor-pointer font-medium hover:bg-muted transition-colors list-none flex items-center gap-2 min-h-[44px]">
                    <svg
                      className="h-4 w-4 text-primary-600 dark:text-primary-400 transition-transform duration-200 group-open:rotate-90 shrink-0"
                      viewBox="0 0 16 16"
                      fill="currentColor"
                      aria-hidden="true"
                    >
                      <path d="M6 3l5 5-5 5V3z" />
                    </svg>
                    Audio matn
                  </summary>
                  <div className="px-6 pb-6 pt-2 border-t border-border">
                    <p className="font-mono text-sm leading-relaxed text-muted-foreground whitespace-pre-wrap">
                      {session.transcript}
                    </p>
                  </div>
                </details>
              )}

              {/* View full detail link */}
              {recordingId && (
                <a
                  href={`/virtual-office/history`}
                  className="inline-flex items-center gap-2 text-sm text-primary-700 dark:text-primary-400 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-800 rounded"
                >
                  Seanslar tarixini ko&apos;rish →
                </a>
              )}
            </div>
          )}

          {/* Background panel — optimistic "still processing" notice (mobile parity) */}
          {state === "background" && (
            <div
              role="status"
              className="rounded-xl border border-amber-200 bg-amber-50 dark:bg-amber-950/20 dark:border-amber-800 p-6 text-center space-y-3"
            >
              <p className="text-amber-700 dark:text-amber-400 font-medium">
                Fonda ishlanmoqda
              </p>
              <p className="text-sm text-amber-600 dark:text-amber-500">
                Yozuv yuborildi va serverda tahlil qilinmoqda. Bir necha
                daqiqadan so&apos;ng natijani seanslar tarixidan ko&apos;ring.
              </p>
              <div className="flex items-center justify-center gap-3 pt-1">
                <a
                  href="/virtual-office/history"
                  className="px-5 py-2.5 min-h-[44px] bg-amber-600 text-white rounded-lg text-sm font-medium hover:bg-amber-700 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-600 focus-visible:ring-offset-2 inline-flex items-center"
                >
                  Tarixni ochish
                </a>
                <button
                  onClick={() => {
                    reset();
                    setSession(null);
                  }}
                  className="px-5 py-2.5 min-h-[44px] rounded-lg text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-800 inline-flex items-center"
                >
                  Yangi yozuv
                </button>
              </div>
            </div>
          )}

          {/* Error panel */}
          {state === "error" && (
            <div
              role="alert"
              className="rounded-xl border border-red-200 bg-red-50 dark:bg-red-950/20 dark:border-red-800 p-6 text-center space-y-3"
            >
              <p className="text-red-700 dark:text-red-400 font-medium">
                Xatolik yuz berdi
              </p>
              <p className="text-sm text-red-600 dark:text-red-500">
                {errorMessage ?? "Noma'lum xatolik. Iltimos qayta urinib ko'ring."}
              </p>
              <button
                onClick={() => {
                  reset();
                  setSession(null);
                }}
                className="mt-2 px-5 py-2.5 min-h-[44px] bg-red-600 text-white rounded-lg text-sm font-medium hover:bg-red-700 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-600 focus-visible:ring-offset-2"
              >
                Qayta urinish
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
