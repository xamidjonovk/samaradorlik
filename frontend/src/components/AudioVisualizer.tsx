/**
 * AudioVisualizer — live mic waveform / level meter.
 *
 * Drives an `AnalyserNode` off the supplied `MediaStream` and paints a
 * vertical-bar spectrum on a canvas via `requestAnimationFrame`. Also
 * exposes a coarse `silent` flag so the parent can show a "no audio
 * detected" hint when the bars stay flat.
 *
 * Stops drawing + closes the AudioContext as soon as `stream` becomes
 * null (Stop / Pause), so it does not keep the mic indicator on.
 */
"use client";

import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

interface AudioVisualizerProps {
  /** Live MediaStream. When null the visualizer renders an idle bar row. */
  stream: MediaStream | null;
  /** Container className. Height defaults to 48 px. */
  className?: string;
  /** Number of bars; defaults to 32. */
  bars?: number;
}

const SILENCE_THRESHOLD = 6; // 0-255 — below this we call it "silence"
const SILENCE_HOLDOFF_MS = 1200; // wait this long before flagging silent

export function AudioVisualizer({
  stream,
  className,
  bars = 32,
}: AudioVisualizerProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const rafRef = useRef<number | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const lastSoundAtRef = useRef<number>(performance.now());
  const [silent, setSilent] = useState(true);

  useEffect(() => {
    if (!stream) {
      // Reset on stream removal — repaint flat bars and stop animation.
      cleanup();
      paintFlat();
      setSilent(true);
      return;
    }

    const audioCtx = new AudioContext();
    const source = audioCtx.createMediaStreamSource(stream);
    const analyser = audioCtx.createAnalyser();
    analyser.fftSize = 256; // 128 frequency bins
    source.connect(analyser);

    ctxRef.current = audioCtx;
    analyserRef.current = analyser;

    const buffer = new Uint8Array(analyser.frequencyBinCount);
    const silentRef = { current: true };

    const draw = () => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      analyser.getByteFrequencyData(buffer);
      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);

      const barWidth = w / bars;
      const binsPerBar = Math.floor(buffer.length / bars);
      let peak = 0;

      for (let i = 0; i < bars; i++) {
        // Average a slice of the FFT for each bar
        let sum = 0;
        for (let j = 0; j < binsPerBar; j++) {
          sum += buffer[i * binsPerBar + j];
        }
        const v = sum / binsPerBar; // 0-255
        if (v > peak) peak = v;

        const barHeight = (v / 255) * h;
        const x = i * barWidth + barWidth * 0.15;
        const y = h - barHeight;
        const bw = barWidth * 0.7;

        // Tailwind primary red when loud, muted gray when quiet — gradient by level
        const intensity = v / 255;
        const r = Math.round(60 + intensity * 195); // 60 → 255
        const g = Math.round(30 + intensity * 40);
        const b = Math.round(30 + intensity * 40);
        ctx.fillStyle = `rgb(${r}, ${g}, ${b})`;
        ctx.fillRect(x, y, bw, barHeight);
      }

      const now = performance.now();
      if (peak > SILENCE_THRESHOLD) {
        lastSoundAtRef.current = now;
        if (silentRef.current) {
          silentRef.current = false;
          setSilent(false);
        }
      } else if (
        !silentRef.current &&
        now - lastSoundAtRef.current > SILENCE_HOLDOFF_MS
      ) {
        silentRef.current = true;
        setSilent(true);
      }

      rafRef.current = requestAnimationFrame(draw);
    };

    rafRef.current = requestAnimationFrame(draw);

    return cleanup;

    function cleanup() {
      if (rafRef.current != null) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
      analyserRef.current = null;
      if (ctxRef.current) {
        ctxRef.current.close().catch(() => {});
        ctxRef.current = null;
      }
    }

    function paintFlat() {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      const w = canvas.width;
      const h = canvas.height;
      ctx.clearRect(0, 0, w, h);
      const barWidth = w / bars;
      ctx.fillStyle = "rgb(75, 75, 75)";
      const flat = Math.max(2, h * 0.05);
      for (let i = 0; i < bars; i++) {
        const x = i * barWidth + barWidth * 0.15;
        const bw = barWidth * 0.7;
        ctx.fillRect(x, h - flat, bw, flat);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stream, bars]);

  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <canvas
        ref={canvasRef}
        width={400}
        height={48}
        className="w-full h-12 rounded-md bg-muted"
        aria-hidden
      />
      <p
        className={cn(
          "text-[11px] font-medium transition-colors",
          stream
            ? silent
              ? "text-amber-600 dark:text-amber-400"
              : "text-emerald-600 dark:text-emerald-400"
            : "text-muted-foreground"
        )}
        aria-live="polite"
      >
        {!stream && "Yozuvga tayyor"}
        {stream && silent && "Ovoz aniqlanmadi — mikrofon ulanganmi?"}
        {stream && !silent && "Ovoz qabul qilinmoqda"}
      </p>
    </div>
  );
}
