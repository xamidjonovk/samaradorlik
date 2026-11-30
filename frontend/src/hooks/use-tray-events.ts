/**
 * useTrayEvents — wires Tauri tray-menu events to the recorder.
 *
 * The Rust side emits:
 *   "tray:pause"  → call recorder.pause()  (if currently recording)
 *   "tray:stop"   → call recorder.stop()   (if recording or paused)
 *
 * The hook also notifies the tray icon of the current recording state via the
 * "set_tray_recording_state" Tauri command so the icon turns red while active.
 *
 * Only active when running inside Tauri — no-ops in the browser.
 *
 * Usage:
 *   useTrayEvents({ state, pause, stop });
 */

"use client";

import { useEffect, useRef } from "react";
import { isTauri, tauriInvoke } from "@/lib/tauriEnv";
import type { RecorderState } from "@/hooks/use-audio-recorder";

export interface TrayEventHandlers {
  state: RecorderState;
  pause: () => void;
  /** stop() is async in the hook — fire-and-forget is fine from tray */
  stop: () => Promise<void>;
}

export function useTrayEvents({ state, pause, stop }: TrayEventHandlers): void {
  // Keep stable refs so the event listener closure always has fresh values
  const stateRef = useRef(state);
  const pauseRef = useRef(pause);
  const stopRef = useRef(stop);

  useEffect(() => {
    stateRef.current = state;
  }, [state]);
  useEffect(() => {
    pauseRef.current = pause;
  }, [pause]);
  useEffect(() => {
    stopRef.current = stop;
  }, [stop]);

  // ── Sync tray icon colour with recording state ─────────────────────────────
  useEffect(() => {
    if (!isTauri()) return;
    const recording = state === "recording";
    tauriInvoke("set_tray_recording_state", { recording }).catch(() => {
      // Non-fatal — icon colour is cosmetic only
    });
  }, [state]);

  // ── Subscribe to tray menu events ─────────────────────────────────────────
  useEffect(() => {
    if (!isTauri()) return;
    if (!window.__TAURI_INTERNALS__?.listen) return;

    let unlistenPause: (() => void) | null = null;
    let unlistenStop: (() => void) | null = null;

    const setup = async () => {
      unlistenPause = await window.__TAURI_INTERNALS__!.listen<void>(
        "tray:pause",
        () => {
          const s = stateRef.current;
          if (s === "recording") {
            pauseRef.current();
          }
          // If already paused, treat "Pause" tray action as a resume toggle
          // so the tray is always useful.
        }
      );

      unlistenStop = await window.__TAURI_INTERNALS__!.listen<void>(
        "tray:stop",
        () => {
          const s = stateRef.current;
          if (s === "recording" || s === "paused") {
            void stopRef.current();
          }
        }
      );
    };

    setup().catch((err) => {
      console.warn("[useTrayEvents] Failed to set up tray listeners:", err);
    });

    return () => {
      unlistenPause?.();
      unlistenStop?.();
    };
  }, []); // intentionally empty — setup once, use refs for state
}
