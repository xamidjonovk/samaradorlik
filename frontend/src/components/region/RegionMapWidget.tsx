"use client";
/* Dashboard widgeti — /region/map interaktiv xaritasining ixcham varianti.
 * `dashboard:region_map` ruxsati bilan boshqariladi (default: admin).
 * Ma'lumotlar region endpointlaridan (region:view) keladi.
 * Hudud tanlanganda o'ng tomonda batafsil statistika paneli ochiladi. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { regionApi } from "@hokimiyat/shared/api";
import { Card, CardContent } from "@/components/ui/card";
import { MSIcon } from "@/components/ui/ms-icon";
import { MapView } from "./MapView";
import { EChart } from "./EChart";
import { fmt } from "@/lib/region/helpers";
import { forecastOption } from "@/lib/region/options";
import "./region.css";

export default function RegionMapWidget() {
  const metaQuery = useQuery({
    queryKey: ["region", "meta"],
    queryFn: () => regionApi.meta().then((r: any) => r.data),
    staleTime: 5 * 60_000,
  });
  const meta = metaQuery.data;

  const inds = useMemo(
    () => (meta?.indicators || []).filter((i: any) => i.block_num),
    [meta],
  );
  const defaultIid = useMemo(() => {
    const pov = inds.find((i: any) => i.name_cyr?.startsWith("Камбағаллик"));
    return (pov || inds[0])?.id as number | undefined;
  }, [inds]);

  const [iid, setIid] = useState<number | undefined>(undefined);
  const [year, setYear] = useState<number>(2025);
  const [picked, setPicked] = useState<string | null>(null);
  const activeIid = iid ?? defaultIid;

  const rankQ = useQuery({
    queryKey: ["region", "rank", activeIid, year],
    queryFn: () => regionApi.rank(activeIid as number, year).then((r: any) => r.data),
    enabled: !!activeIid,
  });
  const rk = rankQ.data;

  return (
    <Card>
      <CardContent className="p-6">
        <div className="text-base font-bold text-[#343C6A] dark:text-foreground mb-4">
          Hududiy tahlil
        </div>
        <div className="region-root">
          {!meta ? (
            <div className="loader" />
          ) : (
            <>
              <div className="controls" style={{ marginBottom: 12 }}>
                <select
                  value={activeIid}
                  onChange={(e) => { setIid(Number(e.target.value)); setPicked(null); }}
                >
                  {inds.map((i: any) => (
                    <option key={i.id} value={i.id}>{i.name_lat}</option>
                  ))}
                </select>
                <select
                  value={year}
                  onChange={(e) => { setYear(Number(e.target.value)); setPicked(null); }}
                >
                  {(meta.years || []).map((y: number) => (
                    <option key={y} value={y}>{y}</option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-1 lg:grid-cols-[2fr_1fr] gap-3.5 items-start">
                {/* min-w-0 lets the canvas track shrink with the box on resize;
                    without it the grid column keeps the chart's intrinsic width
                    and the canvas overflows (overlaps the side panel). */}
                <div className="min-w-0">
                  {rk ? (
                    <MapView
                      items={rk.items}
                      indicator={rk.indicator}
                      lowerIsBetter={rk.lower_is_better}
                      onSelect={(dbName) => setPicked(dbName)}
                      style={{ width: "100%", height: 420 }}
                      showZoomButtons
                    />
                  ) : (
                    <div className="loader" />
                  )}
                </div>
                <div className="scroll-thin min-w-0" style={{ height: 420, overflowY: "auto", paddingRight: 6 }}>
                  {picked && rk && activeIid ? (
                    <MapDetailPanel meta={meta} dbName={picked} iid={activeIid} />
                  ) : (
                    <>
                      <h3 style={{ fontSize: 14, fontWeight: 600 }}>Hudud statistikasi</h3>
                      <div className="empty" style={{ padding: "40px 0", fontSize: 13 }}>
                        Xaritadan hudud tanlang
                      </div>
                    </>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

/* O'ng panel — tanlangan hudud bo'yicha batafsil statistika (MapTab side-panel
 * ixcham varianti). To'liq tahlil uchun /region/map ga havola. */
function MapDetailPanel({ meta, dbName, iid }: any) {
  const t = meta.territories.find((x: any) => x.name_lat === dbName);
  const ovQ = useQuery({
    queryKey: ["region", "overview", t?.id],
    queryFn: () => regionApi.overview(t.id).then((r: any) => r.data),
    enabled: !!t,
  });
  const serQ = useQuery({
    queryKey: ["region", "series", t?.id, iid, 1],
    queryFn: () => regionApi.series(t.id, iid, 1).then((r: any) => r.data),
    enabled: !!t,
  });
  if (!t) return <div className="empty">Ma&apos;lumot yo&apos;q</div>;
  if (!ovQ.data || !serQ.data) return <div className="loader" />;
  const ov = ovQ.data;
  const ser = serQ.data;
  const last = ser.points.filter((p: any) => p.value != null).slice(-1)[0];
  return (
    <>
      <h3 style={{ fontSize: 14, fontWeight: 600 }}>{t.name_lat}</h3>
      <div className="sub" style={{ marginTop: 2 }}>
        {ser.indicator.name_lat}: <b>{fmt(last?.value)}</b>
        {ser.rank ? ` · viloyatda #${ser.rank}/${ser.rank_total}` : ""}
      </div>
      <EChart style={{ width: "100%", height: 150 }} option={forecastOption(ser)} />
      <ul className="insight-list" style={{ marginTop: 8 }}>
        {(ser.insights || []).slice(0, 2).map((i: string, idx: number) => (
          <li key={idx} style={{ fontSize: 12 }}>{i}</li>
        ))}
      </ul>
      <table style={{ width: "100%", fontSize: 12, borderCollapse: "collapse", marginTop: 8 }}>
        <tbody>
          {ov.kpis.slice(0, 6).map((k: any) => (
            <tr key={k.indicator_id} style={{ borderTop: "1px solid var(--r-border)" }}>
              <td style={{ padding: "5px 4px", color: "var(--r-muted)" }}>{k.label}</td>
              <td style={{ textAlign: "right", fontWeight: 600 }}>
                {fmt(k.value)} <span style={{ color: "var(--r-muted)", fontWeight: 400 }}>{k.unit}</span>
              </td>
              <td style={{ textAlign: "right" }}>
                <span className="badge rank">#{k.rank ?? "—"}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Link
        href="/region/map"
        className="text-xs text-primary hover:underline"
        style={{ display: "inline-flex", alignItems: "center", gap: 4, marginTop: 10 }}
      >
        To&apos;liq tahlil va prognoz <MSIcon name="arrow_forward" width={14} height={14} />
      </Link>
    </>
  );
}
