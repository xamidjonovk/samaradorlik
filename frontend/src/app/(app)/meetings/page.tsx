"use client";

import { useEffect, useState } from "react";
import Cookies from "js-cookie";
import { AudioRecorder } from "@/components/AudioRecorder";
import { AiTaskReviewPanel } from "@/components/AiTaskReviewPanel";
import {
  registerAudioUploadSW,
  unregisterAudioUploadSW,
} from "@/lib/audioUploadSW";

export default function MeetingsPage() {
  // Session id of the most recently ended session — triggers the review panel.
  const [endedSessionId, setEndedSessionId] = useState<string | null>(null);

  useEffect(() => {
    const token = Cookies.get("access_token");
    if (token) {
      void registerAudioUploadSW(token);
    }
    return () => {
      void unregisterAudioUploadSW();
    };
  }, []);

  return (
    <div className="mx-auto w-full max-w-3xl p-4 md:p-6 flex flex-col gap-6">
      <header className="mb-2">
        <h1 className="text-xl font-semibold">Yig'ilishlar</h1>
        <p className="text-sm text-muted-foreground">
          Mikrofon orqali yig'ilishni yozib oling. AI tahlil tugagach vazifa
          takliflari ko'rib chiqish uchun quyida paydo bo'ladi.
        </p>
      </header>

      <AudioRecorder micOnly onSessionEnd={setEndedSessionId} />

      {endedSessionId && (
        <section>
          <AiTaskReviewPanel sessionId={endedSessionId} />
        </section>
      )}
    </div>
  );
}
