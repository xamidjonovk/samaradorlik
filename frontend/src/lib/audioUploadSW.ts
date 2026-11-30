/**
 * audioUploadSW — main-thread interface for the audio upload Service Worker.
 *
 * Handles:
 *  - Registration of audio-upload-sw.js
 *  - Sending the auth token to the SW after login / page load
 *  - Triggering an upload pass whenever a new chunk is enqueued
 *  - Listening for progress/error events from the SW
 *
 * Token bridge (projects-lvco):
 *  - Subscribes to apiClient.onTokenRefreshed so every successful refresh
 *    automatically pushes { type: "auth/token", token, expiresAt } to the SW.
 *  - Listens for { type: "auth/refresh-needed" } from the SW: triggers a
 *    single-flight refresh via refreshAccessToken() and pushes the result back.
 *  - No chunks are dropped on auth failure — the SW marks them "pending" and
 *    resumes once a fresh token arrives.
 */

import { onTokenRefreshed, refreshAccessToken } from "@/lib/apiClient";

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

/** Unsubscribe from apiClient token-refresh notifications. */
let unsubTokenRefresh: (() => void) | null = null;

// ─── public API ───────────────────────────────────────────────────────────────

/**
 * Register the audio upload SW and push the current auth token to it.
 * Safe to call multiple times — re-registration is idempotent.
 *
 * Also wires up the bidirectional token bridge:
 *   main → SW: initial token + every subsequent refresh via onTokenRefreshed
 *   SW → main: auth/refresh-needed triggers a single-flight refresh
 */
export async function registerAudioUploadSW(
  token: string,
  expiresAt?: number
): Promise<void> {
  if (typeof window === "undefined" || !("serviceWorker" in navigator)) return;

  try {
    registration = await navigator.serviceWorker.register(SW_PATH, {
      scope: SW_SCOPE,
    });

    // Wait for the SW to become active before sending the token.
    const sw = await getActiveSW(registration);

    // Send initial token using the new auth/token message type.
    // Also send legacy SET_AUTH_TOKEN for backward compat while SW is updated.
    const exp = expiresAt ?? Date.now() + 3600 * 1000;
    sw.postMessage({ type: "auth/token", token, expiresAt: exp });
    sw.postMessage({ type: "SET_AUTH_TOKEN", token });

    // Set up the message listener from the SW (only once).
    if (!messageListener) {
      messageListener = (event: MessageEvent) => {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const data = event.data as Record<string, any> | null | undefined;
        const msgType: string = data?.type ?? "";

        if (msgType === "UPLOAD_PROGRESS" || msgType === "UPLOAD_ERROR") {
          handlers.forEach((h) => h(data as SWEvent));
          return;
        }

        if (msgType === "auth/refresh-needed") {
          // SW hit a 401 uploading a chunk — refresh and push fresh token back.
          refreshAccessToken()
            .then((freshToken) => {
              // onTokenRefreshed listener below will broadcast; we also push
              // directly in case the listener fires before promise resolves.
              _broadcastAuthToken(freshToken, Date.now() + 3600 * 1000);
            })
            .catch(() => {
              // apiClient already redirects to /login on hard failure.
            });
        }
      };
      navigator.serviceWorker.addEventListener("message", messageListener);
    }

    // Subscribe to every successful token refresh and push to the SW.
    if (!unsubTokenRefresh) {
      unsubTokenRefresh = onTokenRefreshed((freshToken, freshExpiresAt) => {
        _broadcastAuthToken(freshToken, freshExpiresAt);
      });
    }
  } catch (err) {
    console.error("[audioUploadSW] Registration failed:", err);
  }
}

/**
 * Push a fresh auth token to the active SW.
 * Call this after token refresh or login.
 */
export async function updateSWToken(
  token: string,
  expiresAt?: number
): Promise<void> {
  if (!registration) return;
  const sw = await getActiveSW(registration);
  const exp = expiresAt ?? Date.now() + 3600 * 1000;
  sw.postMessage({ type: "auth/token", token, expiresAt: exp });
  sw.postMessage({ type: "SET_AUTH_TOKEN", token });
}

/**
 * Post { type: "auth/token" } to all active SW clients.
 * Used by the refresh-subscriber so SW resumes pending_auth chunks.
 */
function _broadcastAuthToken(token: string, expiresAt: number): void {
  if (!navigator.serviceWorker?.controller) return;
  navigator.serviceWorker.controller.postMessage({
    type: "auth/token",
    token,
    expiresAt,
  });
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
  if (unsubTokenRefresh) {
    unsubTokenRefresh();
    unsubTokenRefresh = null;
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
