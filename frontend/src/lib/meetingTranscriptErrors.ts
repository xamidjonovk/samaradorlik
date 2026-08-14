export interface TranscriptMessage {
  title: string;
  hint?: string;
  tone: "info" | "error";
  canRetry: boolean;
}

/** 425 means the worker is still processing. It is never a terminal UI error. */
export function shouldPollTranscript(status: number | null): boolean {
  return status === 425;
}

/** Briefly absorb network/server blips; persistent failures remain user-actionable. */
export function shouldRetryTranscriptTransport(
  status: number | null,
  attempt: number
): boolean {
  return (status === null || status >= 500) && attempt < 3;
}

export function transcriptMessage(
  status: number | null,
  detail: string
): TranscriptMessage {
  if (status === 425) {
    return {
      title: "Transkripsiya tayyorlanmoqda.",
      hint: "Audio hajmiga qarab bu jarayon bir necha daqiqa davom etishi mumkin.",
      tone: "info",
      canRetry: false,
    };
  }

  if (status === 401 || status === 403) {
    return {
      title: "Transkripsiyani ko'rishga ruxsat yo'q.",
      hint: "Sessiya muddati tugagan bo'lishi mumkin. Sahifani yangilang yoki qayta kiring.",
      tone: "error",
      canRetry: false,
    };
  }

  if (status === 404) {
    return {
      title: "Transkripsiya topilmadi.",
      hint: "Sessiya yakunlangan, ammo transkripsiya saqlanmagan. Yig'ilishlar ro'yxatini yangilang.",
      tone: "error",
      canRetry: false,
    };
  }

  if (status === 422) {
    if (detail.includes("no chunks in MinIO")) {
      return {
        title: "Audio yozuvi serverga yetib bormagan.",
        hint: "Tarmoq uzilgani sabab audio bo'laklari saqlanmagan. Yangi yozuv boshlang.",
        tone: "error",
        canRetry: false,
      };
    }
    if (detail.includes("audio_too_short")) {
      return {
        title: "Audio juda qisqa.",
        hint: "Kamida 5 soniya tushunarli nutq yozib, yangi sessiya boshlang.",
        tone: "error",
        canRetry: false,
      };
    }
    if (detail.includes("audio_silent")) {
      return {
        title: "Audioda nutq aniqlanmadi.",
        hint: "Mikrofon yoqilganini va ovoz yetarlicha balandligini tekshirib, qayta yozing.",
        tone: "error",
        canRetry: false,
      };
    }
    if (detail.includes("openai_empty_response") || detail.includes("gemini_empty_response")) {
      return {
        title: "Audio matnga aylantirilmadi.",
        hint: "Ovoz tushunarsiz yoki shovqinli bo'lishi mumkin. Shu audioni yana bir marta qayta ishlash mumkin.",
        tone: "error",
        canRetry: true,
      };
    }
    if (detail.includes("gemini_blocked_")) {
      return {
        title: "Audio transkripsiya xizmati tomonidan bloklandi.",
        hint: "Saqlangan audioni yana bir marta qayta ishlash mumkin.",
        tone: "error",
        canRetry: true,
      };
    }
    if (detail.includes("OPENAI_API_KEY") || detail.includes("OpenAI API xatosi (401)")) {
      return {
        title: "Transkripsiya xizmati sozlanmagan.",
        hint: "Server administratori OpenAI kalitini tekshirishi kerak.",
        tone: "error",
        canRetry: false,
      };
    }
    if (detail.toLowerCase().includes("ffmpeg")) {
      return {
        title: "Audio faylini tayyorlashda xatolik yuz berdi.",
        hint: "Saqlangan audioni qayta ishlash uchun yana urinib ko'ring.",
        tone: "error",
        canRetry: true,
      };
    }
    return {
      title: "Transkripsiya muvaffaqiyatsiz tugadi.",
      hint: detail || "Saqlangan audioni qayta ishlash uchun yana urinib ko'ring.",
      tone: "error",
      canRetry: true,
    };
  }

  return {
    title: "Transkripsiya xizmatiga ulanib bo'lmadi.",
    hint: "Tarmoq yoki serverdagi vaqtinchalik xatolik. Qayta urinib ko'ring.",
    tone: "error",
    canRetry: false,
  };
}
