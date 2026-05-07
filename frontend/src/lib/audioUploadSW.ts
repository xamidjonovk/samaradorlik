/**
 * audioUploadSW — main-thread interface for the audio upload Service Worker.
 *
 * Handles:
 *  - Registration of audio-upload-sw.js
 *  - Sending the auth token to the SW after login / page load
 *  - Triggering an upload pass whenever a new chunk is enqueued
 *  - Listening for progress/error events from the SW
 */

const SW_PATH = "/audio-upload-sw.js";
const SW_SCOPE = "/";

export type SWUploadProgressEvent = {
  type: "UPLOAD_PROGRESS";
  chunkId: string;
  sessionId: string;
  sequence: number;
};

export type SWUploadErrorEvent = {
  type: "UPLOAD_ERROR";
  chunkId: string;
  sessionId: string;
  error: string;
};

export type SWEvent = SWUploadProgressEvent | SWUploadErrorEvent;

type SWEventHandler = (event: SWEvent) => void;

// ─── module-level state ───────────────────────────────────────────────────────

let registration: ServiceWorkerRegistration | null = null;
let messageListener: ((event: MessageEvent) => void) | null = null;
const handlers: Set<SWEventHandler> = new Set();

// ─── public API ───────────────────────────────────────────────────────────────

/**
 * Register the audio upload SW and push the current auth token to it.
 * Safe to call multiple times — re-registration is idempotent.
 */
export async function registerAudioUploadSW(token: string): Promise<void> {
  if (typeof window === "undefined" || !("serviceWorker" in navigator)) return;

  try {
    registration = await navigator.serviceWorker.register(SW_PATH, {
      scope: SW_SCOPE,
    });

    // Wait for the SW to become active before sending the token
    const sw = await getActiveSW(registration);
    sw.postMessage({ type: "SET_AUTH_TOKEN", token });

    // Set up the message listener from the SW (only once)
    if (!messageListener) {
      messageListener = (event: MessageEvent) => {
        const data = event.data as SWEvent;
        if (data?.type === "UPLOAD_PROGRESS" || data?.type === "UPLOAD_ERROR") {
          handlers.forEach((h) => h(data));
        }
      };
      navigator.serviceWorker.addEventListener("message", messageListener);
    }
  } catch (err) {
    console.error("[audioUploadSW] Registration failed:", err);
  }
}

/**
 * Push a fresh auth token to the active SW.
 * Call this after token refresh or login.
 */
export async function updateSWToken(token: string): Promise<void> {
  if (!registration) return;
  const sw = await getActiveSW(registration);
  sw.postMessage({ type: "SET_AUTH_TOKEN", token });
}

/**
 * Tell the SW to start an upload pass immediately.
 * Call this after enqueuing a new chunk.
 */
export function triggerSWUpload(): void {
  const sw = navigator.serviceWorker?.controller;
  if (sw) {
    sw.postMessage({ type: "TRIGGER_UPLOAD" });
  }
}

/**
 * Subscribe to SW progress and error events.
 * Returns an unsubscribe function.
 */
export function onSWEvent(handler: SWEventHandler): () => void {
  handlers.add(handler);
  return () => handlers.delete(handler);
}

/**
 * Unregister the SW and remove the message listener.
 * Useful for logout.
 */
export async function unregisterAudioUploadSW(): Promise<void> {
  if (messageListener) {
    navigator.serviceWorker?.removeEventListener("message", messageListener);
    messageListener = null;
  }
  if (registration) {
    await registration.unregister();
    registration = null;
  }
}

// ─── internal helpers ─────────────────────────────────────────────────────────

/**
 * Wait until the SW has an active worker, then return it.
 * Handles the installing → waiting → active lifecycle.
 */
function getActiveSW(reg: ServiceWorkerRegistration): Promise<ServiceWorker> {
  return new Promise((resolve) => {
    if (reg.active) {
      resolve(reg.active);
      return;
    }

    const sw = reg.installing || reg.waiting;
    if (!sw) {
      // Try to get the controller (already active from a previous load)
      if (navigator.serviceWorker.controller) {
        resolve(navigator.serviceWorker.controller);
        return;
      }
    }

    const target = sw || reg.installing;
    if (!target) {
      // Fallback: poll controller
      const interval = setInterval(() => {
        if (navigator.serviceWorker.controller) {
          clearInterval(interval);
          resolve(navigator.serviceWorker.controller);
        }
      }, 100);
      return;
    }

    target.addEventListener("statechange", function onStateChange() {
      if (target.state === "activated") {
        target.removeEventListener("statechange", onStateChange);
        resolve(target);
      }
    });
  });
}
