"use client";
/* Yengil ECharts React o'rovi — region_analyzer mkChart() o'rnida.
 * init bir marta; option o'zgarsa setOption; unmountda dispose; resize kuzatadi. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useRef } from "react";
import * as echarts from "echarts";

type Props = {
  option: any;
  className?: string;
  style?: React.CSSProperties;
  events?: Record<string, (params: any) => void>;
  onInit?: (chart: echarts.ECharts) => void;
  notMerge?: boolean;
};

export function EChart({ option, className, style, events, onInit, notMerge = true }: Props) {
  const elRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const onInitRef = useRef(onInit);
  onInitRef.current = onInit;

  // init once
  useEffect(() => {
    if (!elRef.current) return;
    const chart = echarts.init(elRef.current, undefined, { renderer: "canvas" });
    chartRef.current = chart;
    onInitRef.current?.(chart);
    // Defer resize to the next frame: calling chart.resize() synchronously inside
    // the ResizeObserver callback re-lays-out the DOM during observation, which
    // trips "ResizeObserver loop completed with undelivered notifications" on
    // window resize. rAF moves it out of the callback and breaks the loop.
    let raf = 0;
    const ro = new ResizeObserver(() => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        if (chartRef.current && !chartRef.current.isDisposed()) {
          chartRef.current.resize();
        }
      });
    });
    ro.observe(elRef.current);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  // option updates
  useEffect(() => {
    if (chartRef.current && option) {
      chartRef.current.setOption(option, notMerge);
    }
  }, [option, notMerge]);

  // event (re)binding
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart || !events) return;
    const names = Object.keys(events);
    names.forEach((n) => chart.on(n, events[n] as any));
    return () => {
      names.forEach((n) => chart.off(n));
    };
  }, [events]);

  return <div ref={elRef} className={className} style={style} />;
}
