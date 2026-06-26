"use client";

import { useEffect, useRef, useCallback } from "react";

interface AudioWaveformProps {
  analyser: AnalyserNode | null;
  isActive: boolean;
  isPaused?: boolean;
}

const BAR_WIDTH = 4;
const BAR_GAP = 2;
const BAR_RADIUS = 2;
// Primary blue color for bars
const BAR_COLOR_ACTIVE = "#2563EB";
const BAR_COLOR_PAUSED = "#F59E0B";
const BAR_COLOR_IDLE = "#BFDBFE";

export function AudioWaveform({ analyser, isActive, isPaused = false }: AudioWaveformProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animFrameRef = useRef<number>(0);
  const dataArrayRef = useRef<Uint8Array<ArrayBuffer> | null>(null);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas || !analyser) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    // Initialize frequency data array once
    if (!dataArrayRef.current) {
      const bufLen = analyser.frequencyBinCount;
      dataArrayRef.current = new Uint8Array(bufLen) as Uint8Array<ArrayBuffer>;
    }

    analyser.getByteFrequencyData(dataArrayRef.current);

    const { width, height } = canvas;
    ctx.clearRect(0, 0, width, height);

    const barColor = isPaused ? BAR_COLOR_PAUSED : BAR_COLOR_ACTIVE;
    const totalBarWidth = BAR_WIDTH + BAR_GAP;
    const numBars = Math.floor(width / totalBarWidth);
    const centerY = height / 2;

    // Sample evenly across the frequency data
    const dataLen = dataArrayRef.current.length;

    for (let i = 0; i < numBars; i++) {
      // Map bar index to frequency bin index
      const dataIdx = Math.floor((i / numBars) * dataLen);
      const value = dataArrayRef.current[dataIdx]!;
      // Normalize 0-255 to a fraction of half-height, minimum 3px visible
      const barHalfHeight = Math.max(3, (value / 255) * centerY);

      const x = i * totalBarWidth;

      ctx.fillStyle = barColor;

      // Draw upper half bar
      ctx.beginPath();
      ctx.roundRect(
        x,
        centerY - barHalfHeight,
        BAR_WIDTH,
        barHalfHeight,
        [BAR_RADIUS, BAR_RADIUS, 0, 0]
      );
      ctx.fill();

      // Draw lower half (mirror) with slight opacity for depth
      ctx.globalAlpha = 0.4;
      ctx.beginPath();
      ctx.roundRect(
        x,
        centerY,
        BAR_WIDTH,
        barHalfHeight,
        [0, 0, BAR_RADIUS, BAR_RADIUS]
      );
      ctx.fill();
      ctx.globalAlpha = 1;
    }

    if (!isPaused) {
      animFrameRef.current = requestAnimationFrame(draw);
    }
  }, [analyser, isPaused]);

  // Draw idle state (flat minimal bars)
  const drawIdle = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const { width, height } = canvas;
    ctx.clearRect(0, 0, width, height);

    const totalBarWidth = BAR_WIDTH + BAR_GAP;
    const numBars = Math.floor(width / totalBarWidth);
    const centerY = height / 2;

    ctx.fillStyle = BAR_COLOR_IDLE;
    for (let i = 0; i < numBars; i++) {
      const x = i * totalBarWidth;
      ctx.beginPath();
      ctx.roundRect(x, centerY - 3, BAR_WIDTH, 3, BAR_RADIUS);
      ctx.fill();
    }
  }, []);

  // Handle canvas resize
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const ro = new ResizeObserver(() => {
      const parent = canvas.parentElement;
      if (parent) {
        canvas.width = parent.clientWidth;
        canvas.height = 80;
      }
    });
    ro.observe(canvas.parentElement ?? canvas);
    // Initial size
    const parent = canvas.parentElement;
    if (parent) {
      canvas.width = parent.clientWidth;
      canvas.height = 80;
    }
    return () => ro.disconnect();
  }, []);

  // Start/stop animation loop
  useEffect(() => {
    cancelAnimationFrame(animFrameRef.current);
    dataArrayRef.current = null;

    if (isActive && !isPaused && analyser) {
      draw();
    } else if (isActive && isPaused && analyser) {
      // Draw one frozen frame
      draw();
    } else {
      drawIdle();
    }

    return () => {
      cancelAnimationFrame(animFrameRef.current);
    };
  }, [isActive, isPaused, analyser, draw, drawIdle]);

  return (
    <div
      className="w-full"
      role="img"
      aria-label="Ovoz to'lqin ko'rsatkichi"
    >
      <canvas
        ref={canvasRef}
        className="w-full h-20 rounded-lg"
        style={{ height: 80 }}
      />
    </div>
  );
}
