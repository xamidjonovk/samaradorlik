"use client";

/**
 * Qoralama va tarix panellari uchun umumiy bo'laklar.
 *
 * `OriginalBlock` — hokim yuborgan asl mazmun. Faqat ko'rsatadi: bu yerda
 * hech qanday tahrirlash yoki o'chirish yo'li yo'q, chunki asl murojaat
 * o'zgarmas audit yozuvi.
 */

import { useCallback } from "react";

import { MSIcon } from "@/components/ui/ms-icon";
import type { Submission } from "@/lib/assistantApi";

import { S } from "./strings";

const STATE_STYLE: Record<string, string> = {
  new: "bg-slate-100 text-slate-700",
  analyzing: "bg-blue-100 text-blue-700",
  editing: "bg-amber-100 text-amber-800",
  routed: "bg-emerald-100 text-emerald-700",
  failed: "bg-red-100 text-red-700",
};

const STATE_LABEL: Record<string, string> = {
  new: S.stateNew,
  analyzing: S.stateAnalyzing,
  editing: S.stateEditing,
  routed: S.stateRouted,
  failed: S.stateFailed,
};

const MODALITY_LABEL: Record<string, string> = {
  voice: S.modalityVoice,
  text: S.modalityText,
  file: S.modalityFile,
  mixed: S.modalityMixed,
};

export function StateBadge({ state }: { state: string }) {
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
        STATE_STYLE[state] ?? "bg-slate-100 text-slate-700"
      }`}
    >
      <MSIcon
        name={
          state === "routed"
            ? "task_alt"
            : state === "failed"
              ? "error"
              : state === "analyzing"
                ? "hourglass_top"
                : "edit_note"
        }
        className="h-3.5 w-3.5"
        aria-hidden="true"
      />
      {STATE_LABEL[state] ?? state}
    </span>
  );
}

export function ModalityBadge({ modality }: { modality: string }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-medium text-slate-700">
      <MSIcon
        name={
          modality === "voice"
            ? "mic"
            : modality === "file"
              ? "attach_file"
              : modality === "mixed"
                ? "layers"
                : "edit_note"
        }
        className="h-3.5 w-3.5"
        aria-hidden="true"
      />
      {MODALITY_LABEL[modality] ?? modality}
    </span>
  );
}

export function formatWhen(iso: string): string {
  try {
    return new Date(iso).toLocaleString("uz-UZ", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

/**
 * MediaRecorder chiqargan WebM ning EBML sarlavhasida `Duration` elementi
 * bo'lmaydi, shu sababli brauzer davomiylikni `Infinity` deb biladi va plyer
 * `0:00 / 0:00` ko'rsatadi — yozuv butun bo'lsa ham.
 *
 * Yechim standart: metama'lumot kelgach oxiriga qarab bir marta "sakrash"
 * qilinadi, brauzer haqiqiy davomiylikni hisoblaydi, keyin boshiga qaytariladi.
 * Bu server Range so'rovlarini qo'llagani uchun ishlaydi.
 */
function useRecoverDuration() {
  return useCallback((el: HTMLAudioElement | null) => {
    if (!el || el.dataset.durationFixed === "1") return;
    el.dataset.durationFixed = "1";
    const onMeta = () => {
      if (el.duration !== Infinity) return;
      const onChange = () => {
        if (el.duration === Infinity) return;
        el.removeEventListener("durationchange", onChange);
        el.currentTime = 0;
      };
      el.addEventListener("durationchange", onChange);
      // Oxiridan ancha uzoq nuqta — brauzer chinakam oxirига tushadi.
      el.currentTime = 1e101;
    };
    el.addEventListener("loadedmetadata", onMeta);
  }, []);
}

export function OriginalBlock({ submission }: { submission: Submission | null }) {
  const attachAudio = useRecoverDuration();
  if (!submission) return null;
  return (
    <section className="rounded-lg border bg-muted/30 p-3" aria-label={S.originalTitle}>
      <div className="flex items-center gap-2">
        <MSIcon name="inbox" className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
        <span className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
          {S.originalTitle}
        </span>
        <span className="ml-auto">
          <ModalityBadge modality={submission.modality} />
        </span>
      </div>

      {submission.transcript && (
        <div className="mt-2">
          <p className="text-[11px] font-semibold text-muted-foreground">
            {S.originalTranscript}
          </p>
          <p className="mt-0.5 whitespace-pre-wrap text-xs leading-relaxed">
            {submission.transcript}
          </p>
        </div>
      )}

      {submission.text_input && (
        <div className="mt-2">
          <p className="text-[11px] font-semibold text-muted-foreground">{S.originalText}</p>
          <p className="mt-0.5 whitespace-pre-wrap text-xs leading-relaxed">
            {submission.text_input}
          </p>
        </div>
      )}

      {submission.audio_url && (
        <div className="mt-2">
          <p className="text-[11px] font-semibold text-muted-foreground">{S.originalAudio}</p>
          {/* eslint-disable-next-line jsx-a11y/media-has-caption */}
          <audio
            ref={attachAudio}
            controls
            preload="metadata"
            src={submission.audio_url}
            className="mt-1 w-full"
          />
        </div>
      )}

      {submission.files.length > 0 && (
        <div className="mt-2">
          <p className="text-[11px] font-semibold text-muted-foreground">{S.originalFiles}</p>
          <ul className="mt-1 space-y-1">
            {submission.files.map((f) => (
              <li key={f.id} className="flex items-center gap-2 text-xs">
                <MSIcon name="description" className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
                {f.url ? (
                  <a
                    href={f.url}
                    target="_blank"
                    rel="noreferrer"
                    className="truncate text-primary hover:underline"
                  >
                    {f.filename}
                  </a>
                ) : (
                  <span className="truncate">{f.filename}</span>
                )}
                <span className="ml-auto shrink-0 text-[11px] text-muted-foreground">
                  {(f.size_bytes / (1024 * 1024)).toFixed(1)} MB
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
