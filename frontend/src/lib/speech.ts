"use client";

/**
 * Brauzerning Web Speech API si ustidan ingichka qatlam — AI javobini ovoz
 * bilan o'qish uchun.
 *
 * Nega brauzer TTS: hech qanday yangi backend/servis kerak emas, javob darhol
 * eshitiladi. O'zbekcha (uz-UZ) ovoz OS da bo'lmasligi mumkin — o'shanda
 * turkcha, keyin ruscha ovozga tushamiz: lotin o'zbek imlosi fonetik, shu
 * ovozlar bilan matn tushunarli o'qiladi. Hech biri bo'lmasa tizimning
 * standart ovozi ishlatiladi.
 */

const VOICE_PREFERENCE = ["uz", "tr", "ru"];

/** Chrome uzun utterance ni ~15 soniyada uzib qo'yadi — gaplarga bo'lib navbatlaymiz. */
const MAX_CHUNK_CHARS = 180;

export function speechSupported(): boolean {
  return typeof window !== "undefined" && "speechSynthesis" in window;
}

/** Ovozlar ro'yxati brauzerda asinxron yuklanadi — birinchi chaqiruvda bo'sh bo'lishi mumkin. */
function loadVoices(): Promise<SpeechSynthesisVoice[]> {
  return new Promise((resolve) => {
    const existing = window.speechSynthesis.getVoices();
    if (existing.length > 0) {
      resolve(existing);
      return;
    }
    let settled = false;
    const done = () => {
      if (settled) return;
      settled = true;
      resolve(window.speechSynthesis.getVoices());
    };
    window.speechSynthesis.addEventListener("voiceschanged", done, { once: true });
    // Ba'zi brauzerlarda voiceschanged umuman otilmaydi — kutib qolmaymiz.
    setTimeout(done, 1000);
  });
}

function pickVoice(voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice | null {
  for (const prefix of VOICE_PREFERENCE) {
    const match = voices.find((v) => v.lang.toLowerCase().startsWith(prefix));
    if (match) return match;
  }
  return null;
}

/** Matnni gap chegarasida ~MAX_CHUNK_CHARS bo'laklarga ajratadi. */
function chunk(text: string): string[] {
  const sentences = text
    .replace(/\s+/g, " ")
    .trim()
    .split(/(?<=[.!?])\s+/)
    .filter(Boolean);

  const out: string[] = [];
  let buf = "";
  for (const s of sentences) {
    if (buf && buf.length + s.length + 1 > MAX_CHUNK_CHARS) {
      out.push(buf);
      buf = s;
    } else {
      buf = buf ? `${buf} ${s}` : s;
    }
  }
  if (buf) out.push(buf);
  return out.length > 0 ? out : [text];
}

export function stopSpeaking(): void {
  if (!speechSupported()) return;
  window.speechSynthesis.cancel();
}

export interface SpeakHandlers {
  onStart?: () => void;
  onEnd?: () => void;
  onError?: () => void;
}

/**
 * Matnni ovoz bilan o'qiydi. Oldingi o'qish bekor qilinadi.
 * Brauzer qo'llamasa `false` qaytaradi (chaqiruvchi matnni ko'rsatib qo'yaveradi).
 */
export async function speak(text: string, handlers: SpeakHandlers = {}): Promise<boolean> {
  if (!speechSupported() || !text.trim()) return false;

  window.speechSynthesis.cancel();

  const voices = await loadVoices();
  const voice = pickVoice(voices);
  const parts = chunk(text);
  let started = false;

  parts.forEach((part, i) => {
    const u = new SpeechSynthesisUtterance(part);
    if (voice) u.voice = voice;
    u.lang = voice?.lang ?? "uz-UZ";
    u.rate = 0.98;
    u.pitch = 1;
    u.onstart = () => {
      if (started) return;
      started = true;
      handlers.onStart?.();
    };
    if (i === parts.length - 1) u.onend = () => handlers.onEnd?.();
    u.onerror = () => handlers.onError?.();
    window.speechSynthesis.speak(u);
  });

  return true;
}
