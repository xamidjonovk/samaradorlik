/**
 * Hard recording cap. Long recordings produce more tasks than Gemini can emit
 * inside max_output_tokens (the JSON truncated mid-string and task splitting
 * failed). 5 min of Opus is also ~1 MB, comfortably under the backend's
 * GEMINI_INLINE_AUDIO_MAX_BYTES, so every capture stays on the fast inline
 * STT path instead of the slower Files-API upload.
 */
export const MAX_RECORDING_SECONDS = 300;

/** Warn this many seconds before the cap so the user can wrap up. */
export const RECORDING_WARN_SECONDS = 30;

/**
 * RecorderService encapsulates MediaRecorder + Web Audio API for capturing
 * audio with real-time waveform analysis.
 *
 * Recording auto-stops at MAX_RECORDING_SECONDS. Auto-stop is a normal stop —
 * audio captured so far is kept and handed to onAutoStop, never discarded.
 */
export class RecorderService {
  private mediaRecorder: MediaRecorder | null = null;
  private audioContext: AudioContext | null = null;
  private analyserNode: AnalyserNode | null = null;
  private sourceNode: MediaStreamAudioSourceNode | null = null;
  private stream: MediaStream | null = null;
  private chunks: Blob[] = [];
  private limitTimer: ReturnType<typeof setTimeout> | null = null;
  /** Wall-clock ms when the current limit window was armed. */
  private limitStartedAt = 0;
  /** Seconds of recording budget left when the window was armed. */
  private limitRemaining = MAX_RECORDING_SECONDS;
  /** Fired when the cap is reached; the consumer runs its normal stop path. */
  private onAutoStop: (() => void) | null = null;

  /** Preferred MIME type, with fallback */
  private static getMimeType(): string {
    const types = [
      "audio/webm;codecs=opus",
      "audio/webm",
      "audio/ogg;codecs=opus",
      "audio/mp4",
    ];
    for (const type of types) {
      if (MediaRecorder.isTypeSupported(type)) return type;
    }
    return "";
  }

  /**
   * Request microphone access and initialize audio pipeline.
   * Must be called before start().
   */
  async init(): Promise<void> {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        sampleRate: 48000,
      },
    });

    // Set up Web Audio analyser for waveform visualization
    this.audioContext = new AudioContext();
    this.analyserNode = this.audioContext.createAnalyser();
    // FFT size 256 gives 128 frequency bins — enough for a smooth waveform bar chart
    this.analyserNode.fftSize = 256;
    this.analyserNode.smoothingTimeConstant = 0.8;

    this.sourceNode = this.audioContext.createMediaStreamSource(this.stream);
    this.sourceNode.connect(this.analyserNode);
    // Do NOT connect to destination — avoid feedback loop
  }

  /**
   * Start recording. Requires init() to have been called.
   *
   * @param onAutoStop Called once when MAX_RECORDING_SECONDS is hit. The
   *   consumer should run its usual stop+submit path — the audio is intact.
   */
  start(onAutoStop?: () => void): void {
    if (!this.stream) throw new Error("init() ni avval chaqiring");

    this.chunks = [];
    this.onAutoStop = onAutoStop ?? null;
    const mimeType = RecorderService.getMimeType();
    const options: MediaRecorderOptions = mimeType ? { mimeType } : {};

    this.mediaRecorder = new MediaRecorder(this.stream, options);
    this.mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) this.chunks.push(e.data);
    };
    // Collect data every 250ms for streaming-friendly chunking
    this.mediaRecorder.start(250);
    this.armLimit(MAX_RECORDING_SECONDS);
  }

  /** (Re)arm the auto-stop timer for `seconds` of further recording. */
  private armLimit(seconds: number): void {
    this.clearLimit();
    this.limitStartedAt = Date.now();
    this.limitRemaining = seconds;
    this.limitTimer = setTimeout(() => {
      this.limitTimer = null;
      this.onAutoStop?.();
    }, seconds * 1000);
  }

  private clearLimit(): void {
    if (this.limitTimer !== null) {
      clearTimeout(this.limitTimer);
      this.limitTimer = null;
    }
  }

  /**
   * Pause recording (browser must support it — most do).
   *
   * Paused time must not burn the cap, so the timer is suspended and the
   * unused remainder is carried over to resume().
   */
  pause(): void {
    if (this.mediaRecorder?.state === "recording") {
      this.mediaRecorder.pause();
      const usedMs = Date.now() - this.limitStartedAt;
      this.limitRemaining = Math.max(0, this.limitRemaining - usedMs / 1000);
      this.clearLimit();
    }
  }

  /**
   * Resume a paused recording.
   */
  resume(): void {
    if (this.mediaRecorder?.state === "paused") {
      this.mediaRecorder.resume();
      this.armLimit(this.limitRemaining);
    }
  }

  /**
   * Stop recording and return the captured audio as a Blob.
   */
  stop(): Promise<Blob> {
    return new Promise((resolve, reject) => {
      if (!this.mediaRecorder) {
        reject(new Error("MediaRecorder mavjud emas"));
        return;
      }

      this.mediaRecorder.onstop = () => {
        const mimeType = this.mediaRecorder?.mimeType ?? "audio/webm";
        const blob = new Blob(this.chunks, { type: mimeType });
        this.cleanup();
        resolve(blob);
      };

      this.mediaRecorder.onerror = (e) => {
        reject(new Error(`Yozish xatoligi: ${e.type}`));
      };

      if (
        this.mediaRecorder.state === "recording" ||
        this.mediaRecorder.state === "paused"
      ) {
        this.mediaRecorder.stop();
      }
    });
  }

  /**
   * Returns the AnalyserNode so the waveform component can read frequency data.
   */
  getAnalyser(): AnalyserNode | null {
    return this.analyserNode;
  }

  /**
   * Returns current MediaRecorder state.
   */
  getState(): RecordingState | null {
    return this.mediaRecorder?.state ?? null;
  }

  /**
   * Release all resources.
   */
  private cleanup(): void {
    // Before anything else — a surviving timer would fire onAutoStop after
    // teardown and drive a stop() on a dead MediaRecorder.
    this.clearLimit();
    this.onAutoStop = null;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.sourceNode?.disconnect();
    this.audioContext?.close();
    this.stream = null;
    this.sourceNode = null;
    this.analyserNode = null;
    this.audioContext = null;
    this.mediaRecorder = null;
  }

  /**
   * Force cleanup — call on component unmount.
   */
  destroy(): void {
    if (
      this.mediaRecorder?.state === "recording" ||
      this.mediaRecorder?.state === "paused"
    ) {
      this.mediaRecorder.stop();
    }
    this.cleanup();
  }
}
