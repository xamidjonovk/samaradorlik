/**
 * /review/[sessionId] — per-session reviewer queue.
 *
 * Left: utterance list (click to seek audio)
 * Center/Top: AudioPlayerWithSeek
 * Right: ReviewerTaskCard list
 *
 * Projects: projects-v3fx
 */
"use client";

import { use, useEffect, useRef, useState } from "react";
import { getUtterances, listCandidates } from "@/lib/reviewApi";
import type { SessionUtterance, AiCandidate } from "@/lib/reviewApi";
import { AudioPlayerWithSeek } from "@/components/AudioPlayerWithSeek";
import type { AudioPlayerHandle } from "@/components/AudioPlayerWithSeek";
import { ReviewerTaskCard } from "@/components/ReviewerTaskCard";
import { SpeakerMapModal } from "@/components/SpeakerMapModal";

interface PageProps {
  params: Promise<{ sessionId: string }>;
}

export default function ReviewSessionPage({ params }: PageProps) {
  const { sessionId } = use(params);
  const audioRef = useRef<AudioPlayerHandle>(null);

  const [utterances, setUtterances] = useState<SessionUtterance[]>([]);
  const [candidates, setCandidates] = useState<AiCandidate[]>([]);
  const [reviewedIds, setReviewedIds] = useState<Set<string>>(new Set());
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [speakerModalOpen, setSpeakerModalOpen] = useState(false);

  // Track which segment to auto-pause at
  const [activeSegmentEnd, setActiveSegmentEnd] = useState<number | null>(null);

  useEffect(() => {
    async function load() {
      try {
        const [utterancesResp, candidatesResp] = await Promise.all([
          getUtterances(sessionId).catch(() => null),
          listCandidates(sessionId, "pending_review"),
        ]);
        setUtterances(utterancesResp?.utterances ?? []);
        setCandidates(candidatesResp.data);
      } catch (err) {
        setError((err as Error).message);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [sessionId]);

  function handleReviewed(id: string, action: "approved" | "rejected") {
    setReviewedIds((prev) => new Set([...prev, id]));
  }

  function handleUtteranceClick(utt: SessionUtterance) {
    audioRef.current?.seekToMs(utt.start_ms);
    setActiveSegmentEnd(utt.end_ms);
  }

  const pendingCandidates = candidates.filter((c) => !reviewedIds.has(c.id));
  const totalCandidates = candidates.length;
  const reviewedCount = reviewedIds.size;

  const uniqueSpeakerIds = [...new Set(utterances.map((u) => u.speaker_id))];
  const hasMultipleSpeakers = uniqueSpeakerIds.length > 1;

  function handleSpeakersSaved(nameMap: Record<string, string>) {
    setUtterances((prev) =>
      prev.map((u) =>
        nameMap[u.speaker_id] ? { ...u, speaker_name: nameMap[u.speaker_id] } : u
      )
    );
  }

  if (loading) {
    return (
      <div className="p-6 text-muted-foreground text-sm">Yuklanmoqda...</div>
    );
  }

  if (error) {
    return (
      <div className="p-6 text-destructive text-sm">Xato: {error}</div>
    );
  }

  return (
    <div className="flex flex-col h-full">
      {/* Header: audio player */}
      <div className="border-b px-6 py-4 bg-background">
        <div className="flex items-center justify-between mb-3">
          <h1 className="font-semibold text-base">Ko&apos;rib chiqish</h1>
          <span className="text-xs text-muted-foreground">
            {reviewedCount} / {totalCandidates} ko&apos;rib chiqildi
          </span>
        </div>
        <AudioPlayerWithSeek
          ref={audioRef}
          sessionId={sessionId}
          segmentEndMs={activeSegmentEnd}
          className="max-w-xl"
        />
      </div>

      {/* Main body: utterances + candidates */}
      <div className="flex flex-1 overflow-hidden">
        {/* Left: utterance timeline */}
        <div className="w-72 shrink-0 border-r overflow-y-auto bg-muted/20">
          <div className="p-3 border-b flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Transkript ({utterances.length} ta)
            </h2>
            {hasMultipleSpeakers && (
              <button
                onClick={() => setSpeakerModalOpen(true)}
                className="text-xs text-primary underline-offset-2 hover:underline"
              >
                Spiker aniqlash
              </button>
            )}
          </div>
          {utterances.length === 0 ? (
            <p className="p-4 text-xs text-muted-foreground">Transkript mavjud emas</p>
          ) : (
            <ul className="divide-y">
              {utterances.map((utt) => (
                <li
                  key={utt.idx}
                  className="px-3 py-2 cursor-pointer hover:bg-accent hover:text-accent-foreground transition-colors"
                  onClick={() => handleUtteranceClick(utt)}
                >
                  <div className="flex items-center gap-2 mb-0.5">
                    <span className="text-xs font-medium text-primary">
                      {utt.speaker_name ?? utt.speaker_id}
                    </span>
                    <span className="text-xs text-muted-foreground tabular-nums">
                      {_fmtMs(utt.start_ms)}
                    </span>
                  </div>
                  <p className="text-xs text-foreground line-clamp-2">{utt.text}</p>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Right: candidate cards */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {pendingCandidates.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-full text-center space-y-2">
              <span className="text-3xl">✓</span>
              <p className="font-medium text-sm">Barcha takliflar ko&apos;rib chiqildi!</p>
              <p className="text-xs text-muted-foreground">
                Siz {reviewedCount} ta taklifni ko&apos;rib chiqdingiz.
              </p>
            </div>
          ) : (
            <>
              <p className="text-xs text-muted-foreground px-1">
                {pendingCandidates.length} ta taklif kutmoqda
              </p>
              {pendingCandidates.map((c) => (
                <ReviewerTaskCard
                  key={c.id}
                  candidate={c}
                  audioPlayerRef={audioRef}
                  onReviewed={handleReviewed}
                />
              ))}
            </>
          )}
        </div>
      </div>
      {speakerModalOpen && (
        <SpeakerMapModal
          sessionId={sessionId}
          speakerIds={uniqueSpeakerIds}
          open={speakerModalOpen}
          onClose={() => setSpeakerModalOpen(false)}
          onSaved={handleSpeakersSaved}
        />
      )}
    </div>
  );
}

function _fmtMs(ms: number): string {
  const s = Math.floor(ms / 1000);
  const m = Math.floor(s / 60);
  const sec = s % 60;
  return `${m}:${sec.toString().padStart(2, "0")}`;
}
