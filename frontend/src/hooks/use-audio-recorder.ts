/**
 * useAudioRecorder — React hook that subscribes to the module-level
 * audioRecorder singleton (lib/audioRecorderStore). The recorder lifecycle
 * is decoupled from React component lifecycle so that SPA navigation does
 * not stop an active recording.
 */

"use client";

import { useCallback, useEffect, useSyncExternalStore } from "react";

import {
  audioRecorder,
  type ChunkHandler,
  type RecorderState,
} from "@/lib/audioRecorderStore";

export type { RecorderState };

export interface UseAudioRecorderOptions {
  onChunk: ChunkHandler;
  onStop?: () => void;
  captureMic?: boolean;
  captureSystem?: boolean;
}

export interface UseAudioRecorderResult {
  state: RecorderState;
  errorMessage: string | null;
  sessionId: string | null;
  chunkCount: number;
  stream: MediaStream | null;
  start: (sessionId: string) => Promise<void>;
  stop: () => Promise<void>;
  pause: () => void;
  resume: () => void;
}

export function useAudioRecorder(
  options: UseAudioRecorderOptions,
): UseAudioRecorderResult {
  const { onChunk, onStop, captureMic = true, captureSystem = false } = options;

  const snap = useSyncExternalStore(
    audioRecorder.subscribe,
    audioRecorder.getSnapshot,
    audioRecorder.getSnapshot,
  );

  // Re-bind the singleton's onChunk to the latest closure each render.
  // The previous closure stays bound if the component unmounts (e.g. user
  // navigates away mid-recording) so chunks keep flowing through whatever
  // upload pipeline they were wired to.
  useEffect(() => {
    audioRecorder.setOnChunk(onChunk);
  }, [onChunk]);

  useEffect(() => {
    audioRecorder.setOnStop(onStop ?? null);
  }, [onStop]);

  const start = useCallback(
    (sessionId: string) =>
      audioRecorder.start({ captureMic, captureSystem, sessionId }),
    [captureMic, captureSystem],
  );

  const stop = useCallback(() => audioRecorder.stop(), []);
  const pause = useCallback(() => audioRecorder.pause(), []);
  const resume = useCallback(() => audioRecorder.resume(), []);

  return {
    state: snap.state,
    errorMessage: snap.errorMessage,
    sessionId: snap.sessionId,
    chunkCount: snap.chunkCount,
    stream: snap.stream,
    start,
    stop,
    pause,
    resume,
  };
}
