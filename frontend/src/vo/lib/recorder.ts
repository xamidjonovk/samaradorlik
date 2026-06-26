/**
 * RecorderService encapsulates MediaRecorder + Web Audio API for capturing
 * audio with real-time waveform analysis.
 */
export class RecorderService {
  private mediaRecorder: MediaRecorder | null = null;
  private audioContext: AudioContext | null = null;
  private analyserNode: AnalyserNode | null = null;
  private sourceNode: MediaStreamAudioSourceNode | null = null;
  private stream: MediaStream | null = null;
  private chunks: Blob[] = [];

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
   */
  start(): void {
    if (!this.stream) throw new Error("init() ni avval chaqiring");

    this.chunks = [];
    const mimeType = RecorderService.getMimeType();
    const options: MediaRecorderOptions = mimeType ? { mimeType } : {};

    this.mediaRecorder = new MediaRecorder(this.stream, options);
    this.mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) this.chunks.push(e.data);
    };
    // Collect data every 250ms for streaming-friendly chunking
    this.mediaRecorder.start(250);
  }

  /**
   * Pause recording (browser must support it — most do).
   */
  pause(): void {
    if (this.mediaRecorder?.state === "recording") {
      this.mediaRecorder.pause();
    }
  }

  /**
   * Resume a paused recording.
   */
  resume(): void {
    if (this.mediaRecorder?.state === "paused") {
      this.mediaRecorder.resume();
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
