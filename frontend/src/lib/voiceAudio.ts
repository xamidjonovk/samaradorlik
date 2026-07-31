"use client";

/**
 * TTS ijro navbati — bir vaqtda faqat bitta HTMLAudioElement.
 *
 * Navbat chuqurligi 2 tadan oshmaydi: e'lonlar ijrodan tez kelsa eng eskisi
 * tashlab yuboriladi, aks holda ovoz UI dan orqada qolib ketadi.
 */

const MAX_QUEUE_DEPTH = 2;

type Item = { url: string; onEnd?: () => void };

let queue: Item[] = [];
let current: HTMLAudioElement | null = null;
let currentUrl: string | null = null;
let pumping = false;

function revoke(url: string) {
  try {
    URL.revokeObjectURL(url);
  } catch {
    /* allaqachon bo'shatilgan */
  }
}

async function pump(): Promise<void> {
  if (pumping) return;
  pumping = true;
  try {
    while (queue.length > 0) {
      const item = queue.shift()!;
      const audio = new Audio(item.url);
      current = audio;
      currentUrl = item.url;
      await new Promise<void>((resolve) => {
        audio.onended = () => resolve();
        audio.onerror = () => resolve();
        audio.play().catch(() => resolve());
      });
      current = null;
      currentUrl = null;
      revoke(item.url);
      item.onEnd?.();
    }
  } finally {
    pumping = false;
  }
}

/** Navbatni bo'shatadi va joriy ijroni to'xtatadi. */
export function stopAllAudio(): void {
  for (const item of queue) revoke(item.url);
  queue = [];
  if (current) {
    current.pause();
    current.onended = null;
    current.onerror = null;
    current = null;
  }
  if (currentUrl) {
    revoke(currentUrl);
    currentUrl = null;
  }
}

/** base64 OggOpus ni navbatga qo'shadi. */
export function enqueueOggBase64(b64: string, onEnd?: () => void): void {
  const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  enqueueOggBlob(new Blob([bytes], { type: "audio/ogg" }), onEnd);
}

/** Tayyor OggOpus blobni navbatga qo'shadi. */
export function enqueueOggBlob(blob: Blob, onEnd?: () => void): void {
  const url = URL.createObjectURL(blob);
  queue.push({ url, onEnd });
  while (queue.length > MAX_QUEUE_DEPTH) {
    const dropped = queue.shift();
    if (dropped) revoke(dropped.url);
  }
  void pump();
}
