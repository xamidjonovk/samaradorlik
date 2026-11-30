"use client";

/**
 * Mikrofondan xom LPCM yozib oluvchi.
 *
 * Format shartnomasi SpeechKit v1 talabi bilan aynan mos bo'lishi shart:
 * 16-bit signed LPCM, mono, 16000 Hz, konteynersiz, WAV sarlavhasiz.
 * MediaRecorder webm/opus beradi — shuning uchun u ishlatilmaydi, audio
 * grafdan Float32 kadrlar olinib qo'lda Int16 ga aylantiriladi.
 */

export const PCM_SAMPLE_RATE = 16000;

/** SpeechKit v1 recognize ~30s da uziladi — undan oldin to'xtaymiz. */
export const MAX_RECORD_MS = 25_000;

const BUFFER_SIZE = 4096;

export class PCMRecorder {
  private stream: MediaStream | null = null;
  private ctx: AudioContext | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private processor: ScriptProcessorNode | null = null;
  private analyser: AnalyserNode | null = null;
  private chunks: Int16Array[] = [];
  private capturing = false;

  /** Mikrofon ruxsati + audio graf. Ruxsat berilmasa xato otiladi. */
  async init(): Promise<void> {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
      },
    });

    // Brauzer 16 kHz ni qo'llamasa o'z chastotasini beradi — shuning uchun
    // haqiqiy qiymatni sampleRate() orqali serverga uzatamiz.
    this.ctx = new AudioContext({ sampleRate: PCM_SAMPLE_RATE });
    this.source = this.ctx.createMediaStreamSource(this.stream);

    this.analyser = this.ctx.createAnalyser();
    this.analyser.fftSize = 128;
    this.source.connect(this.analyser);

    this.processor = this.ctx.createScriptProcessor(BUFFER_SIZE, 1, 1);
    this.processor.onaudioprocess = (e) => {
      if (!this.capturing) return;
      const input = e.inputBuffer.getChannelData(0);
      const out = new Int16Array(input.length);
      for (let i = 0; i < input.length; i++) {
        const v = Math.max(-1, Math.min(1, input[i]));
        out[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
      }
      this.chunks.push(out);
    };
    this.source.connect(this.processor);
    // ScriptProcessor destination ga ulanmasa onaudioprocess otilmaydi.
    // Yozuv qaytib eshitilmasligi uchun nol gain orqali ulaymiz.
    const mute = this.ctx.createGain();
    mute.gain.value = 0;
    this.processor.connect(mute);
    mute.connect(this.ctx.destination);
  }

  start(): void {
    this.chunks = [];
    this.capturing = true;
  }

  /** Haqiqiy namuna chastotasi — serverga `sr` sifatida yuboriladi. */
  sampleRate(): number {
    return this.ctx?.sampleRate ?? PCM_SAMPLE_RATE;
  }

  getAnalyser(): AnalyserNode | null {
    return this.analyser;
  }

  /** Yozuvni to'xtatadi, bitta Int16Array buferini qaytaradi va grafni yopadi. */
  stop(): ArrayBuffer {
    this.capturing = false;
    const total = this.chunks.reduce((n, c) => n + c.length, 0);
    const merged = new Int16Array(total);
    let offset = 0;
    for (const c of this.chunks) {
      merged.set(c, offset);
      offset += c.length;
    }
    this.chunks = [];
    this.destroy();
    return merged.buffer;
  }

  /** Har qanday holatda chaqirish xavfsiz. */
  destroy(): void {
    this.capturing = false;
    if (this.processor) {
      this.processor.onaudioprocess = null;
      this.processor.disconnect();
      this.processor = null;
    }
    this.source?.disconnect();
    this.source = null;
    this.analyser = null;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    void this.ctx?.close().catch(() => {});
    this.ctx = null;
  }
}
