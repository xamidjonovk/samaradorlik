/**
 * AudioVisualizer — live mic waveform / level meter.
 *
 * Drives an `AnalyserNode` off the supplied `MediaStream` and paints a
 * single flowing waveform ribbon (mono, theme-aware) via
 * `requestAnimationFrame`. Idle = flat horizontal line; on sound the
 * curve warps, line width grows, and a glow halo blooms — all scaled by
 * RMS. Exposes a coarse `silent` flag for "no audio detected" hints.
 *
 * Stops drawing + closes the AudioContext as soon as `stream` becomes
 * null (Stop / Pause), so it does not keep the mic indicator on.
 */
"use client";

import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

interface AudioVisualizerProps {
  /** Live MediaStream. When null the visualizer renders a single idle line. */
  stream: MediaStream | null;
  /** Container className. Height defaults to 48 px. */
  className?: string;
  /** Curve sample count; defaults to 48. */
  bars?: number;
}

const SILENCE_THRESHOLD = 0.015; // RMS — below this we call it "silence"
const SILENCE_HOLDOFF_MS = 1200;

function readFg(el: HTMLElement): { r: number; g: number; b: number } {
  const c = getComputedStyle(el).color;
  const m = c.match(/\d+(\.\d+)?/g);
  if (!m || m.length < 3) return { r: 0, g: 0, b: 0 };
  return { r: +m[0], g: +m[1], b: +m[2] };
}

export function AudioVisualizer({
  stream,
  className,
  bars = 45,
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
    analyser.fftSize = 2048;
    analyser.smoothingTimeConstant = 0.85; // heavier built-in smoothing
    source.connect(analyser);

    ctxRef.current = audioCtx;
    analyserRef.current = analyser;

    const buffer = new Uint8Array(analyser.fftSize);
    const silentRef = { current: true };
    const ampRef = { current: 0 }; // smoothed amplitude 0..1
    const prevSamples = new Float32Array(bars); // frame-blend state
    const tRef = { current: 0 }; // animated time for noise oscillators

    const draw = () => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      analyser.getByteTimeDomainData(buffer);
      const w = canvas.width;
      const h = canvas.height;
      const midY = h / 2;
      ctx.clearRect(0, 0, w, h);

      const fg = readFg(canvas);
      const points = bars;
      const window = Math.floor(buffer.length / points);

      // RMS + downsample by averaging a window per point (smooths jitter),
      // then low-pass blend with prev frame for temporal smoothness.
      let sqSum = 0;
      const samples: number[] = new Array(points);
      for (let i = 0; i < points; i++) {
        let s = 0;
        const base = i * window;
        for (let k = 0; k < window; k++) {
          s += buffer[base + k] - 128;
        }
        const cur = s / window / 128; // -1..1
        const blended = prevSamples[i] * 0.55 + cur * 0.45;
        prevSamples[i] = blended;
        samples[i] = blended;
        sqSum += blended * blended;
      }
      const rms = Math.sqrt(sqSum / points);

      // Texture layer — multi-octave sines + small random jitter. Scaled by amp
      // later so silent stays clean. Animated `t` keeps the wave alive in motion.
      tRef.current += 0.045;
      const t = tRef.current;
      for (let i = 0; i < points; i++) {
        const n =
          Math.sin(i * 0.55 + t * 1.7) * 0.18 +
          Math.sin(i * 1.3 - t * 2.4) * 0.11 +
          Math.sin(i * 0.27 + t * 0.9) * 0.07 +
          (Math.random() - 0.5) * 0.06;
        samples[i] += n;
      }

      // Smooth amp envelope so loud→quiet collapses gracefully to a line
      const target = Math.min(1, rms * 4);
      ampRef.current += (target - ampRef.current) * 0.18;
      const amp = ampRef.current;

      ctx.lineCap = "round";
      ctx.lineJoin = "round";

      // Build smooth curve path once, stroke twice (glow + main).
      const xs: number[] = new Array(points);
      const ys: number[] = new Array(points);
      const maxAmp = (h / 2 - 3) * amp;
      for (let i = 0; i < points; i++) {
        xs[i] = (i / (points - 1)) * w;
        ys[i] = midY - samples[i] * maxAmp;
      }

      // Catmull-Rom → cubic Bezier for C1-continuous, naturally smooth curves.
      const buildPath = () => {
        ctx.beginPath();
        ctx.moveTo(xs[0], ys[0]);
        for (let i = 0; i < points - 1; i++) {
          const p0x = xs[i - 1] ?? xs[i];
          const p0y = ys[i - 1] ?? ys[i];
          const p1x = xs[i];
          const p1y = ys[i];
          const p2x = xs[i + 1];
          const p2y = ys[i + 1];
          const p3x = xs[i + 2] ?? xs[i + 1];
          const p3y = ys[i + 2] ?? ys[i + 1];
          const cp1x = p1x + (p2x - p0x) / 6;
          const cp1y = p1y + (p2y - p0y) / 6;
          const cp2x = p2x - (p3x - p1x) / 6;
          const cp2y = p2y - (p3y - p1y) / 6;
          ctx.bezierCurveTo(cp1x, cp1y, cp2x, cp2y, p2x, p2y);
        }
      };

      // Glow halo — wide, low alpha. Skips when nearly silent to keep idle line clean.
      if (amp > 0.05) {
        buildPath();
        ctx.strokeStyle = `rgba(${fg.r}, ${fg.g}, ${fg.b}, ${0.08 + amp * 0.18})`;
        ctx.lineWidth = 5 + amp * 10;
        ctx.stroke();
      }

      // Main ribbon — single line, width + alpha rise with amp.
      buildPath();
      ctx.strokeStyle = `rgba(${fg.r}, ${fg.g}, ${fg.b}, ${0.45 + amp * 0.5})`;
      ctx.lineWidth = 1.75 + amp * 2.25;
      ctx.stroke();

      const now = performance.now();
      if (rms > SILENCE_THRESHOLD) {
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
      const fg = readFg(canvas);
      ctx.strokeStyle = `rgba(${fg.r}, ${fg.g}, ${fg.b}, 0.4)`;
      ctx.lineWidth = 2;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(4, h / 2);
      ctx.lineTo(w - 4, h / 2);
      ctx.stroke();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stream, bars]);

  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <canvas
        ref={canvasRef}
        width={400}
        height={48}
        className="w-full h-12 rounded-md bg-muted text-foreground"
        aria-hidden
      />
      <p
        className={cn(
          "text-[11px] font-medium transition-colors",
          stream
            ? silent
              ? "text-amber-600 dark:text-amber-400"
              : "text-emerald-600 dark:text-emerald-400"
            : "text-muted-foreground",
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
