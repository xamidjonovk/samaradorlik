"use client";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DataReportChart } from "@hokimiyat/shared/types";

// Shared palette so every report on the dashboard reads as one system.
const COLORS = [
  "#4F6BED",
  "#16BFA6",
  "#F2994A",
  "#EB5757",
  "#9B51E0",
  "#2D9CDB",
];

const AXIS = {
  stroke: "currentColor",
  fontSize: 11,
  tickLine: false,
  axisLine: false,
};

/** Long Uzbek category labels wreck the axis — clip them, tooltip shows full. */
function shortTick(value: unknown): string {
  const s = String(value ?? "");
  return s.length > 14 ? `${s.slice(0, 13)}…` : s;
}

function numberFmt(value: unknown): string {
  const n = Number(value);
  if (!Number.isFinite(n)) return String(value ?? "");
  return n.toLocaleString("uz-UZ");
}

export function ReportChart({ chart }: { chart: DataReportChart }) {
  const { type, x_key, series, data } = chart;

  if (!data.length || !series.length) {
    return (
      <p className="text-xs text-muted-foreground py-8 text-center">
        Grafik uchun ma&apos;lumot yo&apos;q
      </p>
    );
  }

  if (type === "pie") {
    const key = series[0];
    return (
      <ResponsiveContainer width="100%" height={260}>
        <PieChart>
          <Pie
            isAnimationActive={false}
            data={data}
            dataKey={key}
            nameKey={x_key}
            cx="50%"
            cy="50%"
            outerRadius={90}
            label={(e: { name?: string }) => shortTick(e.name)}
          >
            {data.map((_, i) => (
              <Cell key={i} fill={COLORS[i % COLORS.length]} />
            ))}
          </Pie>
          <Tooltip formatter={numberFmt} />
        </PieChart>
      </ResponsiveContainer>
    );
  }

  const common = (
    <>
      <CartesianGrid strokeDasharray="3 3" className="stroke-border/40" vertical={false} />
      <XAxis dataKey={x_key} tickFormatter={shortTick} interval="preserveStartEnd" {...AXIS} />
      <YAxis tickFormatter={numberFmt} width={54} {...AXIS} />
      <Tooltip formatter={numberFmt} />
      {series.length > 1 && <Legend wrapperStyle={{ fontSize: 11 }} />}
    </>
  );

  if (type === "line") {
    return (
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          {common}
          {series.map((key, i) => (
            <Line
              isAnimationActive={false}
              key={key}
              type="monotone"
              dataKey={key}
              stroke={COLORS[i % COLORS.length]}
              strokeWidth={2}
              dot={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    );
  }

  if (type === "area") {
    return (
      <ResponsiveContainer width="100%" height={260}>
        <AreaChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          {common}
          {series.map((key, i) => (
            <Area
              isAnimationActive={false}
              key={key}
              type="monotone"
              dataKey={key}
              stroke={COLORS[i % COLORS.length]}
              fill={COLORS[i % COLORS.length]}
              fillOpacity={0.18}
              strokeWidth={2}
            />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        {common}
        {series.map((key, i) => (
          <Bar
            key={key}
            dataKey={key}
            fill={COLORS[i % COLORS.length]}
            radius={[4, 4, 0, 0]}
            isAnimationActive={false}
          />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}
