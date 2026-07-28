"use client";

import { create } from "zustand";
import type { RecorderState, Recording } from "@vo/lib/types";

interface RecorderStore {
  // State machine
  state: RecorderState;

  // Active recording data
  recordingId: string | null;
  recordingData: Recording | null;
  audioBlob: Blob | null;
  elapsedSeconds: number;
  mode: "batch" | "streaming";
  errorMessage: string | null;

  // Processing progress (from SSE)
  processingStatus: string | null;

  // Actions
  setState: (s: RecorderState) => void;
  setMode: (mode: "batch" | "streaming") => void;
  setRecordingId: (id: string) => void;
  setRecordingData: (data: Recording) => void;
  setAudioBlob: (blob: Blob) => void;
  setElapsed: (seconds: number) => void;
  setProcessingStatus: (status: string) => void;
  setError: (msg: string) => void;
  setBackground: () => void;
  reset: () => void;
}

const initialState = {
  state: "idle" as RecorderState,
  recordingId: null,
  recordingData: null,
  audioBlob: null,
  elapsedSeconds: 0,
  mode: "batch" as const,
  errorMessage: null,
  processingStatus: null,
};

export const useRecorderStore = create<RecorderStore>((set) => ({
  ...initialState,

  setState: (s) => set({ state: s }),
  setMode: (mode) => set({ mode }),
  setRecordingId: (id) => set({ recordingId: id }),
  setRecordingData: (data) => set({ recordingData: data }),
  setAudioBlob: (blob) => set({ audioBlob: blob }),
  setElapsed: (seconds) => set({ elapsedSeconds: seconds }),
  setProcessingStatus: (status) => set({ processingStatus: status }),
  setError: (msg) => set({ state: "error", errorMessage: msg }),
  setBackground: () => set({ state: "background", errorMessage: null }),
  reset: () => set(initialState),
}));
