"use client";
/* Interaktiv choropleth xarita — region_analyzer drawGeoMap() o'rnida. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useEffect, useMemo, useRef, useState } from "react";
import * as echarts from "echarts";
import { EChart } from "./EChart";
import { ensureToshkentMap, GEO_NAME_REV } from "@/lib/region/helpers";
import { geoMapBuild } from "@/lib/region/options";

type Props = {
  items: any[];
  indicator: any;
  lowerIsBetter?: boolean;
  zoom?: number;
  onSelect?: (dbName: string) => void;
  style?: React.CSSProperties;
  showZoomButtons?: boolean;
};

export function MapView({
  items, indicator, lowerIsBetter, zoom = 1.05, onSelect, style, showZoomButtons,
}: Props) {
  const [ready, setReady] = useState(false);
  const chartRef = useRef<echarts.ECharts | null>(null);
  const updateLabelsRef = useRef<(() => void) | null>(null);
  const curZoom = useRef(zoom);

  useEffect(() => {
    let cancelled = false;
    ensureToshkentMap(echarts).then(() => {
      if (!cancelled) setReady(true);
    });
    return () => { cancelled = true; };
  }, []);

  const built = useMemo(() => {
    if (!ready) return null;
    return geoMapBuild(items, indicator, { lower_is_better: lowerIsBetter, zoom: curZoom.current });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, items, indicator, lowerIsBetter]);

  const events = useMemo(() => {
    if (!built) return undefined;
    return {
      click: (p: any) => {
        const dbName = p.seriesType === "effectScatter" ? p.name : GEO_NAME_REV[p.name];
        if (dbName && onSelect) onSelect(dbName);
      },
      georoam: () => {
        if (updateLabelsRef.current) updateLabelsRef.current();
      },
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [built, onSelect]);

  // Keep the label-scaler bound to the latest data after indicator switches.
  useEffect(() => {
    if (built && chartRef.current) {
      updateLabelsRef.current = built.makeUpdateLabels(chartRef.current);
    }
  }, [built]);

  const zoomBy = (f: number) => {
    const chart = chartRef.current;
    if (!chart) return;
    curZoom.current = Math.min(8, Math.max(0.8, curZoom.current * f));
    chart.setOption({ geo: { zoom: curZoom.current } });
    updateLabelsRef.current?.();
  };

  // Reset view — roam (pan/zoom) has no pan boundary, so a map dragged off the
  // canvas can't be brought back by panning. Re-applying the built option with
  // notMerge clears the accumulated roam offset and restores center + zoom.
  const resetView = () => {
    const chart = chartRef.current;
    if (!chart || !built) return;
    curZoom.current = zoom;
    chart.setOption(built.option, true);
    updateLabelsRef.current = built.makeUpdateLabels(chart);
    updateLabelsRef.current();
  };

  if (!ready || !built) {
    return <div className="loader" />;
  }

  return (
    <div style={{ position: "relative" }}>
      {showZoomButtons && (
        <div style={{ position: "absolute", right: 10, top: 10, zIndex: 5, display: "flex", gap: 6 }}>
          <button className="send-btn" style={{ borderRadius: 12 }} title="Yaqinlashtirish" onClick={() => zoomBy(1.4)}>＋</button>
          <button className="send-btn" style={{ borderRadius: 12 }} title="Uzoqlashtirish" onClick={() => zoomBy(1 / 1.4)}>－</button>
          <button className="send-btn" style={{ borderRadius: 12 }} title="Boshlang'ich ko'rinish" onClick={resetView}>⌂</button>
        </div>
      )}
      <EChart
        option={built.option}
        events={events}
        style={style || { width: "100%", height: 480 }}
        onInit={(chart) => {
          chartRef.current = chart;
          updateLabelsRef.current = built.makeUpdateLabels(chart);
        }}
      />
    </div>
  );
}
