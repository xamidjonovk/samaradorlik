/**
 * tauriEnv — runtime detection of the Tauri desktop shell.
 *
 * Tauri v2 injects `window.__TAURI_INTERNALS__` into the WebView at startup.
 * This is the canonical check recommended by the Tauri team.
 *
 * Usage:
 *   import { isTauri } from "@/lib/tauriEnv";
 *   if (isTauri()) { ... }
 */

declare global {
  interface Window {
    __TAURI_INTERNALS__?: {
      invoke<T>(cmd: string, args?: Record<string, unknown>): Promise<T>;
      /**
       * Subscribe to a global Tauri event. Returns a promise that resolves
       * to an unlisten function.
       */
      listen<T>(
        event: string,
        handler: (payload: { payload: T }) => void
      ): Promise<() => void>;
    };
  }
}

/**
 * Returns true when the Next.js app is running inside a Tauri desktop window.
 * Always false in a regular browser or during SSR.
 */
export function isTauri(): boolean {
  if (typeof window === "undefined") return false;
  return typeof window.__TAURI_INTERNALS__ !== "undefined";
}

/**
 * When inside Tauri, getUserMedia for the microphone works without any
 * screen-share picker because WebKitGTK/WebView2 grants direct OS audio
 * access. getDisplayMedia is only needed in a browser context to capture
 * system audio indirectly via a virtual screen capture device.
 *
 * This helper centralises that decision so the recorder hook does not need
 * to reach for window.__ directly.
 */
/**
 * Invoke a Tauri command from the main thread.
 * Uses window.__TAURI_INTERNALS__.invoke directly — no @tauri-apps/api import
 * required. Safe to call only when isTauri() is true.
 */
export function tauriInvoke<T>(
  cmd: string,
  args?: Record<string, unknown>
): Promise<T> {
  if (!window.__TAURI_INTERNALS__) {
    return Promise.reject(new Error("tauriInvoke called outside of Tauri"));
  }
  return window.__TAURI_INTERNALS__.invoke<T>(cmd, args);
}

export function needsDisplayMediaForSystemAudio(): boolean {
  // Inside Tauri: native audio — no screen-share picker needed.
  if (isTauri()) return false;
  // In browser: system audio can only be captured via getDisplayMedia.
  return typeof navigator !== "undefined" &&
    typeof navigator.mediaDevices?.getDisplayMedia === "function";
}
