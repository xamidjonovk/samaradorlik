"use client";

import { useEffect } from "react";
import Cookies from "js-cookie";
import { AudioRecorder } from "@/components/AudioRecorder";
import {
  registerAudioUploadSW,
  unregisterAudioUploadSW,
} from "@/lib/audioUploadSW";

export default function MeetingsPage() {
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
    <div className="mx-auto w-full max-w-3xl p-4 md:p-6">
      <header className="mb-4">
        <h1 className="text-xl font-semibold">Yig'ilishlar</h1>
        <p className="text-sm text-muted-foreground">
          Mikrofon orqali yig'ilishni yozib oling. Transkript va vazifalar AI
          yordamida avtomatik yaratiladi.
        </p>
      </header>
      <AudioRecorder micOnly />
    </div>
  );
}
