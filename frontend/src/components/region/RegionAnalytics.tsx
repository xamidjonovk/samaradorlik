"use client";
/* Toshkent viloyati hududiy analitik platforma — React porti.
 * region_analyzer/frontend/app.js + index.html dan ko'chirilgan, yadro
 * ilovaning auth/permission qatlami ichida ishlaydi. */
/* eslint-disable @typescript-eslint/no-explicit-any */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { regionApi } from "@hokimiyat/shared/api";
import { useHasPermission } from "@/hooks/use-permissions";
import { MSIcon } from "@/components/ui/ms-icon";
import { EChart } from "./EChart";
import { MapView } from "./MapView";
import { fmt, INTENT_UZ, KIND_UZ } from "@/lib/region/helpers";
import {
  forecastOption, rankOption, heatmapOption, sparkOption, miniOption,
  econComboOption, socialComboOption, priceTrendOption, priceDistrictsOption,
  moversOption, trendOption,
  grpCompositionOption, grpContributionOption, grpInvestmentOption,
  grpLineOption, grpAgriOption, grpDonutOption, grpHBarOption,
} from "@/lib/region/options";
import "./region.css";

const VIRTUAL_REGION = {
  id: 0, code: 0, name_lat: "Toshkent viloyati (umumiy)",
  name_cyr: "Тошкент вилояти", kind: "region",
};

function routeFor(key: string): string {
  if (key === "overview") return "/region";
  if (key.startsWith("block")) return `/region/block/${key.slice(5)}`;
  return `/region/${key}`;
}

const AI_CHIPS = [
  "Eng kambag'al tumanlar qaysi?", "Mol go'shti narxi qanday?",
  "Bu hafta nima qimmatlashdi?", "Xaritada kambag'allikni ko'rsat",
  "Qibray tumanida ishsizlik holati", "Olmaliq sanoati prognozi",
  "Bo'stonliq va Parkent turizmini solishtir", "Eng ko'p investitsiya olgan hudud",
  "Angren aholisi qanday o'smoqda?",
  "ЯҲМ qancha real o'sdi?", "Yashirin iqtisodiyot qancha?",
  "Investitsiya qaytimi qanday?",
];

export default function RegionAnalytics({ initialTab }: { initialTab: string }) {
  const canView = useHasPermission("region:view");
  const router = useRouter();

  const [tid, setTid] = useState(0);
  const [activeTab, setActiveTab] = useState(initialTab);

  // AI / voice state (lives in the shell — header drives the AI tab)
  const [aiInput, setAiInput] = useState("");
  const [aiAnswer, setAiAnswer] = useState<any>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [listening, setListening] = useState(false);
  const recogRef = useRef<any>(null);

  // modal state
  const [modal, setModal] = useState<{ kind: "indicator" | "quality"; iid?: number; tid?: number } | null>(null);

  useEffect(() => setActiveTab(initialTab), [initialTab]);

  const metaQuery = useQuery({
    queryKey: ["region", "meta"],
    queryFn: () => regionApi.meta().then((r: any) => r.data),
    enabled: canView,
    staleTime: 5 * 60_000,
  });

  const meta = useMemo(() => {
    if (!metaQuery.data) return null;
    return {
      ...metaQuery.data,
      territories: [VIRTUAL_REGION, ...metaQuery.data.territories],
    };
  }, [metaQuery.data]);

  const goTab = useCallback((key: string) => {
    setActiveTab(key);
    router.push(routeFor(key));
  }, [router]);

  const askAI = useCallback(async (text: string) => {
    setAiInput(text);
    goTab("ai");
    setAiLoading(true);
    setAiAnswer(null);
    try {
      const d = (await regionApi.aiQuery(text)).data;
      setAiAnswer(d);
    } catch (e: any) {
      setAiAnswer({ error: e?.message || "Xatolik" });
    } finally {
      setAiLoading(false);
    }
  }, [goTab]);

  // voice setup — continuous capture: record until the user presses stop,
  // transcript builds into the search input live, then auto-submits.
  // Chrome's SpeechRecognition fires `end` on silence/short network blips even
  // with continuous=true, which would silently deactivate the button. We keep
  // it alive by auto-restarting while the user still intends to listen, and
  // only hard-stop on real permission/device errors.
  const finalTranscriptRef = useRef("");
  const stoppingRef = useRef(false);   // user pressed stop → submit, do not restart
  const intentRef = useRef(false);     // user wants to be listening
  const restartRef = useRef(0);        // consecutive auto-restart guard
  useEffect(() => {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) return;
    const recog = new SR();
    recog.lang = "uz-UZ";
    recog.continuous = true;
    recog.interimResults = true;
    recog.maxAlternatives = 1;
    recog.onresult = (e: any) => {
      restartRef.current = 0; // real audio came through → reset dead-end guard
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const chunk = e.results[i][0].transcript;
        if (e.results[i].isFinal) finalTranscriptRef.current += chunk + " ";
        else interim += chunk;
      }
      setAiInput((finalTranscriptRef.current + interim).trim());
    };
    recog.onerror = (e: any) => {
      // hard failures: tell the user and give up
      if (e.error === "not-allowed" || e.error === "service-not-allowed" || e.error === "audio-capture") {
        intentRef.current = false; stoppingRef.current = false; setListening(false);
        alert(e.error === "audio-capture"
          ? "Mikrofon topilmadi. Qurilmani tekshiring."
          : "Mikrofonga ruxsat berilmadi. Brauzer manzil panelidagi mikrofon ruxsatini yoqing.");
        return;
      }
      // benign (no-speech / aborted / network blip): onend decides whether to restart
    };
    recog.onend = () => {
      const text = finalTranscriptRef.current.trim();
      if (stoppingRef.current) {            // user pressed stop
        stoppingRef.current = false; intentRef.current = false; setListening(false);
        if (text) askAI(text);
        return;
      }
      if (intentRef.current && restartRef.current < 5) {  // Chrome auto-ended → keep listening
        restartRef.current++;
        try { recog.start(); return; } catch { /* fall through to stop */ }
      }
      intentRef.current = false; setListening(false);     // repeated dead-ends → stop
    };
    recogRef.current = recog;
    return () => { intentRef.current = false; try { recog.abort(); } catch { /* ignore */ } };
  }, [askAI]);

  const toggleListen = () => {
    const recog = recogRef.current;
    if (!recog) {
      alert("Brauzeringiz ovozli qidiruvni qo'llamaydi (Chrome tavsiya etiladi)");
      return;
    }
    if (intentRef.current) {
      // stop recording → submit what was captured (handled in onend)
      stoppingRef.current = true;
      intentRef.current = false;
      setListening(false);
      try { recog.stop(); } catch { /* ignore */ }
    } else {
      finalTranscriptRef.current = "";
      stoppingRef.current = false;
      intentRef.current = true;
      restartRef.current = 0;
      setAiInput("");
      goTab("ai");
      setListening(true);
      try { recog.start(); } catch { /* ignore */ }
    }
  };

  const openIndicator = useCallback((iid: number, tidOverride?: number) => {
    setModal({ kind: "indicator", iid, tid: tidOverride ?? tid });
  }, [tid]);

  if (!canView) {
    return (
      <div className="region-root">
        <div className="r-main">
          <div className="card" style={{ marginTop: 24 }}>
            <p style={{ fontSize: 14 }}>Sizda hududiy tahlilni ko&apos;rish huquqi yo&apos;q.</p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="region-root">
      <header className="r-header">
        <div className="search-wrap">
          <input
            value={aiInput}
            onChange={(e) => setAiInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && aiInput.trim()) askAI(aiInput.trim()); }}
            type="text"
            placeholder="Savol bering: «Qibrayda ishsizlik qanday?», «Eng kambag'al tuman qaysi?», «Sanoat prognozi»..."
          />
          <button className="send-btn" title="Yuborish" onClick={() => { if (aiInput.trim()) askAI(aiInput.trim()); }}>
            <MSIcon name="arrow_upward" width={18} height={18} />
          </button>
          <button
            className={"mic-btn" + (listening ? " listening" : "")}
            title={listening ? "Yozishni to'xtatish" : "Ovozli qidiruv"}
            onClick={toggleListen}
          >
            <MSIcon name={listening ? "stop" : "mic"} width={18} height={18} />
          </button>
        </div>
        {meta && (
          <select className="terr-select" value={tid} onChange={(e) => setTid(Number(e.target.value))}>
            {meta.territories.map((t: any) => (
              <option key={t.id} value={t.id}>{t.name_lat}</option>
            ))}
          </select>
        )}
      </header>

      <main className="r-main">
        {!meta ? (
          <div className="loader" />
        ) : (
          <>
            {activeTab === "overview" && <OverviewTab meta={meta} tid={tid} openIndicator={openIndicator} />}
            {activeTab === "grp" && <GrpTab />}
            {activeTab.startsWith("block") && (
              <BlockTab key={activeTab} meta={meta} tid={tid} blockNum={Number(activeTab.slice(5))} openIndicator={openIndicator} />
            )}
            {activeTab === "rank" && <RankTab meta={meta} />}
            {activeTab === "map" && <MapTab meta={meta} openIndicatorFor={openIndicator} />}
            {activeTab === "narx" && <NarxTab />}
            {activeTab === "forecast" && <ForecastTab meta={meta} tid={tid} />}
            {activeTab === "ai" && (
              <AiTab answer={aiAnswer} loading={aiLoading} listening={listening} meta={meta} onChip={askAI} openIndicatorFor={openIndicator} />
            )}
          </>
        )}
      </main>

      <footer className="r-footer">
        Ma&apos;lumot manbai: tuman/shahar hokimliklari axborot-tahliliy ma&apos;lumotnomalari (2021–2025) ·
        Prognoz: Holt / OLS / CAGR ansambli ·{" "}
        <a onClick={() => setModal({ kind: "quality" })}>Data sifati jurnali</a>
      </footer>

      {modal?.kind === "indicator" && meta && (
        <IndicatorModal tid={modal.tid!} iid={modal.iid!} onClose={() => setModal(null)} />
      )}
      {modal?.kind === "quality" && <QualityModal onClose={() => setModal(null)} />}
    </div>
  );
}

/* ------------------------------- Overview ------------------------------- */
function OverviewTab({ meta, tid, openIndicator }: any) {
  const q = useQuery({
    queryKey: ["region", "overview", tid],
    queryFn: () => regionApi.overview(tid).then((r: any) => r.data),
  });
  if (q.isLoading || !q.data) return <div className="loader" />;
  const data = q.data;
  const years = meta.years;
  return (
    <>
      <div className="kpi-grid">
        {data.kpis.map((k: any) => {
          const up = k.yoy_pct != null && k.yoy_pct >= 0;
          const goodDir = k.lower_is_better ? !up : up;
          const pts = k.series.filter((p: any) => p.value != null);
          return (
            <div className="card kpi" key={k.indicator_id} onClick={() => openIndicator(k.indicator_id)}>
              <div className="label">{k.label}</div>
              <div className="value">{fmt(k.value)} <small>{k.unit}</small></div>
              <div className="meta">
                {k.yoy_pct != null && (
                  <span className={"badge " + (goodDir ? "up" : "down")}>{up ? "▲" : "▼"} {Math.abs(k.yoy_pct)}%</span>
                )}
                {k.rank && <span className="badge rank">#{k.rank}/{k.rank_total}</span>}
              </div>
              <EChart className="spark" option={sparkOption(pts, goodDir)} />
            </div>
          );
        })}
      </div>
      <div className="grid-2">
        <div className="card chart-card">
          <h3>Asosiy iqtisodiy dinamika</h3>
          <div className="sub">{data.territory.name_lat} · 2021–2025</div>
          <EChart className="chart" option={econComboOption(years, data.kpis)} />
        </div>
        <div className="card chart-card">
          <h3>Ijtimoiy ko&apos;rsatkichlar trendi</h3>
          <div className="sub">Ishsizlik va kambag&apos;allik darajasi, %</div>
          <EChart className="chart" option={socialComboOption(years, data.kpis)} />
        </div>
      </div>
    </>
  );
}

/* --------------------------- ЯҲМ (GRP) tab ------------------------------ */
function GrpTab() {
  const q = useQuery({
    queryKey: ["region", "grp"],
    queryFn: () => regionApi.grp().then((r: any) => r.data),
    staleTime: 10 * 60_000,
  });
  if (q.isLoading) return <div className="loader" />;
  if (q.isError || !q.data?.sections) {
    return <div className="card" style={{ marginTop: 24 }}><p style={{ fontSize: 14 }}>ЯҲМ ma&apos;lumotlari topilmadi.</p></div>;
  }
  const s = q.data.sections;
  const h = s.headline || {};
  const emp = s.employment || {};
  const sh = s.shadow || {};
  const eff = s.efficiency_scores || {};

  const kpi = (label: string, value: string, sub?: string, tone?: "up" | "down") => (
    <div className="card kpi" style={{ cursor: "default" }}>
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {sub && <div className="meta"><span className={"badge" + (tone ? " " + tone : "")}>{sub}</span></div>}
    </div>
  );

  return (
    <>
      {/* Sarlavha KPI kartalari — nominal / real / deflyator / ЯИМ ulushi */}
      <div className="kpi-grid">
        {kpi("ЯҲМ hajmi", fmt(h.grp_2026_bln_soum) + " mlrd", `nominal ${h.nominal_growth_pct}%`)}
        {kpi("Real o'sish indeksi", h.real_index_2026_pct + "%", `${h.real_index_2025_pct}% → ${h.real_index_2026_pct}%`, "up")}
        {kpi("Deflyator (inflyatsiya)", h.deflator_2026_pct + "%", `narx ${h.deflator_2026_pct - 100 > 0 ? "+" : ""}${(h.deflator_2026_pct - 100).toFixed(1)}%`, "down")}
        {kpi("ЯИМдаги ulush", h.gdp_share_2026_pct + "%", `${h.gdp_share_2025_pct}% → ${h.gdp_share_2026_pct}%`, "up")}
        {kpi("Yalpi qo'shilgan qiymat", fmt(h.gva_bln_soum) + " mlrd", `${h.gva_share_pct}%`)}
        {kpi("Sof soliqlar", fmt(h.net_taxes_bln_soum) + " mlrd", `${h.net_taxes_share_pct}%`)}
      </div>
      <div className="sub" style={{ margin: "-4px 0 12px" }}>
        Toshkent viloyati · {h.period_label} · nominal {h.nominal_growth_pct}% ≈ real {h.real_index_2026_pct}% × deflyator {h.deflator_2026_pct}%
      </div>

      <div className="grid-2">
        {s.composition && (
          <div className="card chart-card">
            <h3>ЯҲМ tarkibi — tarmoqlar bo&apos;yicha</h3>
            <div className="sub">mlrd so&apos;m · 2025 vs 2026 (I-chorak)</div>
            <EChart className="chart tall" option={grpCompositionOption(s.composition)} />
          </div>
        )}
        {s.contribution && (
          <div className="card chart-card">
            <h3>Real o&apos;sishga qo&apos;shgan hissa</h3>
            <div className="sub">foiz punkt (f.p.) · jami {s.contribution_total?.fp_2025} → {s.contribution_total?.fp_2026} f.p.</div>
            <EChart className="chart tall" option={grpContributionOption(s.contribution)} />
          </div>
        )}
      </div>

      <div className="grid-2">
        {s.investment?.series && (
          <div className="card chart-card">
            <h3>Investitsiya va ЯҲМ qaytimi</h3>
            <div className="sub">{s.investment.note} · 2021–2025</div>
            <EChart className="chart tall" option={grpInvestmentOption(s.investment.series)} />
          </div>
        )}
        {s.cpi?.series && (
          <div className="card chart-card">
            <h3>Inflyatsiya (ИНИ)</h3>
            <div className="sub">Istе&apos;mol narxlari indeksi · 2021–2025</div>
            <EChart className="chart tall" option={grpLineOption(s.cpi.series.map((r: any) => r.year), s.cpi.series.map((r: any) => r.cpi_pct), "ИНИ", "%", "#ef4444")} />
          </div>
        )}
      </div>

      <div className="grid-2">
        {emp.total_k != null && (
          <div className="card chart-card">
            <h3>Bandlik taркiбi</h3>
            <div className="sub">2025 yil · jami {fmt(emp.total_k)} ming kishi</div>
            <EChart className="chart tall" option={grpDonutOption([
              { name: `Rasmiy (${emp.formal_pct}%)`, value: emp.formal_k },
              { name: `Norasmiy (${emp.informal_pct}%)`, value: emp.informal_k },
              { name: `Tashqi migratsiya (${emp.migration_pct}%)`, value: emp.migration_k },
            ])} />
            <div className="sub" style={{ marginTop: 6 }}>
              Norasmiy {fmt(emp.informal_k)} ming kishi → {fmt(emp.informal_income_bln_soum)} mlrd so&apos;m daromad; foydalanilmagan daromad solig&apos;i ≈ {fmt(emp.unused_income_tax_bln_soum)} mlrd so&apos;m
            </div>
          </div>
        )}
        {s.agri_efficiency?.series && (
          <div className="card chart-card">
            <h3>Qishloq xo&apos;jaligi samaradorligi</h3>
            <div className="sub">1 ga ekin maydoniga, ming $ · FAO taqqoslama</div>
            <EChart className="chart tall" option={grpAgriOption(s.agri_efficiency.series)} />
            {s.agri_efficiency.insight && <div className="sub" style={{ marginTop: 6 }}>{s.agri_efficiency.insight}</div>}
          </div>
        )}
      </div>

      {/* Resurs samaradorligi — DEA/SFA sub-scorelar (Toshkent) */}
      {eff.items && (
        <div className="card chart-card">
          <h3>Resurs samaradorligi (DEA/SFA)</h3>
          <div className="sub">{eff.position}</div>
          <div className="kpi-grid" style={{ marginTop: 8 }}>
            {eff.items.map((it: any, i: number) => (
              <div className="card kpi" key={i} style={{ cursor: "default" }}>
                <div className="label">{it.metric_lat}</div>
                <div className="value">{it.value}</div>
                <div className="meta">
                  {it.rank && <span className={"badge " + (it.good ? "up" : "down")}>#{it.rank}/{it.of}</span>}
                  <span className="badge rank" style={{ fontSize: 10 }}>{it.hint}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Yashirin iqtisodiyot — Toshkent viloyati agregatlari */}
      {sh.by_sector && (
        <div className="grid-2">
          <div className="card chart-card">
            <h3>Yashirin iqtisodiyot — sektorlar</h3>
            <div className="sub">
              Kuzatilmaydigan {fmt(sh.nonobserved_bln_soum)} mlrd so&apos;m ({sh.nonobserved_share_pct}%) ·
              yashirin {fmt(sh.hidden_bln_soum)} mlrd ({sh.hidden_share_pct}%), o&apos;tgan yil {fmt(sh.hidden_prev_bln_soum)} → +{fmt(sh.hidden_delta_bln_soum)}
            </div>
            <EChart className="chart tall" option={grpHBarOption(
              sh.by_sector.map((r: any) => ({ name: r.sector_lat, value: r.hidden_bln_soum })), "mlrd so'm", "#7c3aed")} />
          </div>
          <div className="card chart-card">
            <h3>Yashirin baza — ko&apos;chmas mulk va naqd pul</h3>
            <div className="kpi-grid" style={{ marginTop: 4 }}>
              {kpi("Rasmiy narx (1 kv.m)", fmt(sh.realty?.official_mln_soum_sqm) + " mln")}
              {kpi("Bozor narxi (1 kv.m)", fmt(sh.realty?.market_mln_soum_sqm) + " mln", `${sh.realty?.gap_x}× farq`, "down")}
              {kpi("Yashirilgan soliq bazasi", fmt(sh.realty?.hidden_tax_base_bln_soum) + " mlrd")}
              {kpi("Naqd talab o'sishi", "+" + sh.cash?.cash_demand_growth_pct + "%", `naqdsiz ${sh.cash?.cashless_share_from_pct}% → ${sh.cash?.cashless_share_to_pct}%`, "up")}
            </div>
          </div>
        </div>
      )}

      {/* O'sish maqsadlari — +10% ЯҲМ uchun tarmoq deltalari */}
      {s.growth_targets?.items && (
        <div className="card chart-card">
          <h3>O&apos;sish maqsadlari — +10% ЯҲМ uchun</h3>
          <div className="sub">{s.growth_targets.note} · jami {fmt(s.growth_targets.target_total_mln_usd)} mln $</div>
          <EChart className="chart" option={grpHBarOption(
            s.growth_targets.items.map((r: any) => ({ name: r.sector_lat, value: r.delta_mln_usd })), "mln $", "#0ea5e9")} />
        </div>
      )}
    </>
  );
}

/* ------------------------------- Block tab ------------------------------ */
function BlockTab({ tid, blockNum, openIndicator }: any) {
  const q = useQuery({
    queryKey: ["region", "section", tid, blockNum],
    queryFn: () => regionApi.section(tid, blockNum).then((r: any) => r.data),
  });
  if (q.isLoading || !q.data) return <div className="loader" />;
  const sections: Record<string, any[]> = {};
  q.data.items.forEach((it: any) => {
    const s = it.indicator.section_name || "Boshqa";
    (sections[s] = sections[s] || []).push(it);
  });
  const entries = Object.entries(sections).filter(([, items]) =>
    items.some((it) => it.points.some((p: any) => p.value != null)));
  if (!entries.length) return <div className="empty">Bu blok bo&apos;yicha ma&apos;lumot yo&apos;q</div>;
  return (
    <>
      {entries.map(([sec, items]) => (
        <div className="section-block" key={sec}>
          <h2>{sec}</h2>
          <div className="ind-grid">
            {items.map((it: any) => {
              const pts = it.points.filter((p: any) => p.value != null);
              if (!pts.length) return null;
              return (
                <div className="card chart-card kpi" key={it.indicator.id} onClick={() => openIndicator(it.indicator.id)}>
                  <h3 style={{ fontSize: 13 }}>{it.indicator.name_lat}</h3>
                  <EChart className="chart mini" option={miniOption(pts)} />
                </div>
              );
            })}
          </div>
        </div>
      ))}
    </>
  );
}

/* -------------------------------- Rank tab ------------------------------ */
function RankTab({ meta }: any) {
  const inds = meta.indicators.filter((i: any) => i.block_num);
  const defaultInd = inds.find((i: any) => i.name_cyr.startsWith("Камбағаллик")) || inds[0];
  const [iid, setIid] = useState<number>(defaultInd?.id);
  const [year, setYear] = useState<number>(2025);

  const rankQ = useQuery({ queryKey: ["region", "rank", iid, year], queryFn: () => regionApi.rank(iid, year).then((r: any) => r.data), enabled: !!iid });
  const matrixQ = useQuery({ queryKey: ["region", "matrix", iid], queryFn: () => regionApi.matrix(iid).then((r: any) => r.data), enabled: !!iid });

  return (
    <>
      <div className="controls card" style={{ padding: "14px 18px" }}>
        <label>Ko&apos;rsatkich:</label>
        <select value={iid} onChange={(e) => setIid(Number(e.target.value))}>
          {inds.map((i: any) => <option key={i.id} value={i.id}>{i.name_lat}</option>)}
        </select>
        <label>Yil:</label>
        <select value={year} onChange={(e) => setYear(Number(e.target.value))}>
          {meta.years.map((y: number) => <option key={y} value={y}>{y}</option>)}
        </select>
      </div>
      <div className="grid-2">
        <div className="card chart-card">
          <h3>{rankQ.data ? `${rankQ.data.indicator.name_lat} — ${year}${rankQ.data.lower_is_better ? " (past = yaxshi)" : ""}` : "Reyting"}</h3>
          {rankQ.data ? <EChart className="chart tall" option={rankOption(rankQ.data, null)} /> : <div className="loader" />}
        </div>
        <div className="card chart-card">
          <h3>Yillar kesimida issiqlik xaritasi</h3>
          <div className="sub">Hudud × yil (normallashtirilgan)</div>
          {matrixQ.data ? <EChart className="chart tall" option={heatmapOption(matrixQ.data)} /> : <div className="loader" />}
        </div>
      </div>
    </>
  );
}

/* ------------------------------ Forecast tab ---------------------------- */
function ForecastTab({ meta, tid }: any) {
  const inds = meta.indicators.filter((i: any) => i.block_num);
  const defaultInd = inds.find((i: any) => i.name_cyr.startsWith("Жами аҳоли")) || inds[0];
  const [terr, setTerr] = useState<number>(tid);
  const [iid, setIid] = useState<number>(defaultInd?.id);
  const q = useQuery({ queryKey: ["region", "series", terr, iid, 1], queryFn: () => regionApi.series(terr, iid, 1).then((r: any) => r.data), enabled: !!iid });
  const d = q.data;
  return (
    <>
      <div className="controls card" style={{ padding: "14px 18px" }}>
        <label>Hudud:</label>
        <select value={terr} onChange={(e) => setTerr(Number(e.target.value))}>
          {meta.territories.map((t: any) => <option key={t.id} value={t.id}>{t.name_lat}</option>)}
        </select>
        <label>Ko&apos;rsatkich:</label>
        <select value={iid} onChange={(e) => setIid(Number(e.target.value))}>
          {inds.map((i: any) => <option key={i.id} value={i.id}>{i.name_lat}</option>)}
        </select>
      </div>
      <div className="card chart-card">
        <h3>{d ? `${d.indicator.name_lat} — ${d.territory.name_lat}` : "Prognoz"}</h3>
        <div className="sub">
          {d?.forecast
            ? `Model: ${d.forecast.method_label} · Backtest xato: ${d.forecast.backtest_mape}% · CAGR: ${d.forecast.cagr_pct ?? "—"}% · 2026–2027 ishonch oralig'i 80%`
            : d ? "Prognoz uchun kamida 3 yillik ma'lumot kerak" : ""}
        </div>
        {d ? <EChart className="chart tall" option={forecastOption(d)} /> : <div className="loader" />}
        {d && (
          <ul className="insight-list">
            {(d.insights || []).map((i: string, idx: number) => <li key={idx}>{i}</li>)}
            {d.forecast && (
              <li dangerouslySetInnerHTML={{ __html: `2026 prognozi: <b>${fmt(d.forecast.points[0].value)}</b> (${fmt(d.forecast.points[0].low)}–${fmt(d.forecast.points[0].high)}); 2027: <b>${fmt(d.forecast.points[1].value)}</b> (${fmt(d.forecast.points[1].low)}–${fmt(d.forecast.points[1].high)})` }} />
            )}
          </ul>
        )}
      </div>
    </>
  );
}

/* -------------------------------- Map tab ------------------------------- */
function MapTab({ meta, openIndicatorFor }: any) {
  const inds = meta.indicators.filter((i: any) => i.block_num);
  const defaultInd = inds.find((i: any) => i.name_cyr.startsWith("Камбағаллик")) || inds[0];
  const [iid, setIid] = useState<number>(defaultInd?.id);
  const [year, setYear] = useState<number>(2025);
  const [sideName, setSideName] = useState<string | null>(null);

  const rankQ = useQuery({ queryKey: ["region", "rank", iid, year], queryFn: () => regionApi.rank(iid, year).then((r: any) => r.data), enabled: !!iid });
  const rk = rankQ.data;

  return (
    <>
      <div className="controls card" style={{ padding: "14px 18px" }}>
        <label>Ko&apos;rsatkich:</label>
        <select value={iid} onChange={(e) => { setIid(Number(e.target.value)); setSideName(null); }}>
          {inds.map((i: any) => <option key={i.id} value={i.id}>{i.name_lat}</option>)}
        </select>
        <label>Yil:</label>
        <select value={year} onChange={(e) => { setYear(Number(e.target.value)); setSideName(null); }}>
          {meta.years.map((y: number) => <option key={y} value={y}>{y}</option>)}
        </select>
        <span style={{ flex: 1 }} />
        <span style={{ color: "#94a3b8", fontSize: 12 }}>sichqoncha g&apos;ildiragi bilan zoom, surish mumkin</span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: typeof window !== "undefined" && window.innerWidth < 1100 ? "1fr" : "2fr 1fr", gap: 14 }}>
        <div className="card chart-card">
          <h3>{rk ? `${rk.indicator.name_lat} — ${year}${rk.lower_is_better ? " (past = yaxshi)" : ""}` : ""}</h3>
          <div className="sub">Tumanga yoki shahar nuqtasiga bosing — o&apos;ng panelda to&apos;liq statistika</div>
          {rk ? (
            <MapView
              items={rk.items}
              indicator={rk.indicator}
              lowerIsBetter={rk.lower_is_better}
              onSelect={(dbName) => setSideName(dbName)}
              style={{ width: "100%", height: 560 }}
              showZoomButtons
            />
          ) : <div className="loader" />}
        </div>
        <div className="card chart-card">
          {sideName && rk ? (
            <MapSidePanel meta={meta} dbName={sideName} iid={iid} openIndicatorFor={openIndicatorFor} />
          ) : (
            <>
              <h3>Hudud statistikasi</h3>
              <div className="empty" style={{ padding: "30px 0" }}>Xaritadan hudud tanlang</div>
            </>
          )}
        </div>
      </div>
    </>
  );
}

function MapSidePanel({ meta, dbName, iid, openIndicatorFor }: any) {
  const t = meta.territories.find((x: any) => x.name_lat === dbName);
  const ovQ = useQuery({ queryKey: ["region", "overview", t?.id], queryFn: () => regionApi.overview(t.id).then((r: any) => r.data), enabled: !!t });
  const serQ = useQuery({ queryKey: ["region", "series", t?.id, iid, 1], queryFn: () => regionApi.series(t.id, iid, 1).then((r: any) => r.data), enabled: !!t });
  if (!t) return <div className="empty">Ma&apos;lumot yo&apos;q</div>;
  if (!ovQ.data || !serQ.data) return <div className="loader" />;
  const ov = ovQ.data, ser = serQ.data;
  const last = ser.points.filter((p: any) => p.value != null).slice(-1)[0];
  return (
    <>
      <h3>{t.name_lat}</h3>
      <div className="sub" style={{ color: "#64748b", fontSize: 12, marginBottom: 8 }}>
        {ser.indicator.name_lat}: <b>{fmt(last?.value)}</b>
        {ser.rank ? ` · viloyatda #${ser.rank}/${ser.rank_total}` : ""}
      </div>
      <EChart style={{ width: "100%", height: 160 }} option={forecastOption(ser)} />
      <ul className="insight-list" style={{ marginTop: 8 }}>
        {(ser.insights || []).slice(0, 2).map((i: string, idx: number) => <li key={idx} style={{ fontSize: 12 }}>{i}</li>)}
      </ul>
      <h4 style={{ margin: "10px 0 6px", fontSize: 13 }}>Asosiy ko&apos;rsatkichlar (2025)</h4>
      <table style={{ width: "100%", fontSize: 12.5, borderCollapse: "collapse" }}>
        <tbody>
          {ov.kpis.slice(0, 8).map((k: any) => (
            <tr key={k.indicator_id} style={{ borderTop: "1px solid #f1f5f9" }}>
              <td style={{ padding: "5px 4px", color: "#475569" }}>{k.label}</td>
              <td style={{ textAlign: "right", fontWeight: 600 }}>{fmt(k.value)} <span style={{ color: "#94a3b8", fontWeight: 400 }}>{k.unit}</span></td>
              <td style={{ textAlign: "right" }}><span className="badge rank">#{k.rank ?? "—"}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
      <button className="send-btn" style={{ width: "100%", height: 40, marginTop: 10, fontSize: 13 }} onClick={() => openIndicatorFor(iid, t.id)}>
        To&apos;liq tahlil va prognoz →
      </button>
    </>
  );
}

/* -------------------------------- Narx tab ------------------------------ */
function NarxTab() {
  const ovQ = useQuery({ queryKey: ["region", "narx", "overview"], queryFn: () => regionApi.narxOverview().then((r: any) => r.data), retry: false });
  const [pid, setPid] = useState<number | null>(null);

  useEffect(() => {
    if (ovQ.data && pid == null) {
      const beef = ovQ.data.products.find((p: any) => p.product_id === 34);
      setPid(beef ? 34 : ovQ.data.products[0]?.product_id ?? null);
    }
  }, [ovQ.data, pid]);

  if (ovQ.isLoading) return <div className="loader" />;
  if (ovQ.isError || !ovQ.data) {
    return <div className="empty">narxtahlil.uz bilan aloqa o&apos;rnatilmadi. Internet aloqasini tekshiring.</div>;
  }
  const ov = ovQ.data;
  const products = [...ov.products].sort((a: any, b: any) => Math.abs(b.change_pct) - Math.abs(a.change_pct));
  return (
    <>
      <div className="controls card" style={{ padding: "12px 18px", justifyContent: "space-between" }}>
        <div><b>Toshkent viloyati · narxtahlil.uz</b>
          <span style={{ color: "#64748b", fontSize: 13 }}> · {ov.date_visual} holatiga · haftalik yangilanadi</span></div>
        {ov.cpi && <span className="badge rank">Oylik inflyatsiya hissasi: {ov.cpi.current}%</span>}
      </div>
      <div className="kpi-grid" style={{ gridTemplateColumns: "repeat(auto-fill,minmax(200px,1fr))" }}>
        {products.map((p: any) => {
          const up = p.change_pct > 0.05, down = p.change_pct < -0.05;
          return (
            <div className="card kpi" key={p.product_id} onClick={() => setPid(p.product_id)}>
              <div className="label">{p.name}</div>
              <div className="value" style={{ fontSize: 21 }}>{fmt(p.price)} <small>so&apos;m</small></div>
              <div className="meta">
                <span className={"badge " + (down ? "up" : up ? "down" : "rank")}>{up ? "▲" : down ? "▼" : "•"} {Math.abs(p.change_pct)}%</span>
                <span style={{ color: "#94a3b8", fontSize: 11 }}>haftalik</span>
              </div>
            </div>
          );
        })}
      </div>
      {pid != null && <NarxProduct pid={pid} />}
    </>
  );
}

function NarxProduct({ pid }: { pid: number }) {
  const q = useQuery({ queryKey: ["region", "narx", "product", pid], queryFn: () => regionApi.narxProduct(pid, 1).then((r: any) => r.data) });
  const d = q.data;
  const st = d?.stats || {};
  const notes = d ? [
    st.current && `Joriy narx: <b>${fmt(st.current)} so'm</b> (${d.date_visual})`,
    st.year_change_pct != null && `Yillik o'zgarish: <b>${st.year_change_pct > 0 ? "+" : ""}${st.year_change_pct}%</b>, oylik: ${st.month_change_pct > 0 ? "+" : ""}${st.month_change_pct ?? "—"}%`,
    st.volatility_pct != null && `Yil davomida tebranish (volatillik): ${st.volatility_pct}% (min ${fmt(st.min)} — max ${fmt(st.max)})`,
    st.cheapest && `Eng arzon: <b>${st.cheapest.name}</b> (${fmt(st.cheapest.price)}), eng qimmat: <b>${st.dearest.name}</b> (${fmt(st.dearest.price)}) — farq ${st.district_spread_pct}%`,
    d.forecast && `4 haftadan keyin kutilmoqda: <b>≈ ${fmt(d.forecast.points[3].value)} so'm</b>`,
  ].filter(Boolean) : [];
  return (
    <div className="card chart-card">
      <h3>{d ? `${d.name} — 52 haftalik dinamika va 8 haftalik prognoz` : "Yuklanmoqda..."}</h3>
      <div className="sub">{d?.forecast ? `Prognoz: ${d.forecast.method_label} · backtest xato ${d.forecast.backtest_mape}%` : ""}</div>
      {d ? <EChart className="chart tall" option={priceTrendOption(d.region_series, d.forecast, d.name)} /> : <div className="loader" />}
      <ul className="insight-list">
        {notes.map((t: any, i: number) => <li key={i} dangerouslySetInnerHTML={{ __html: t }} />)}
      </ul>
      {d && (
        <>
          <h4 style={{ margin: "14px 0 8px", fontSize: 14 }}>Tumanlar kesimida narx</h4>
          <EChart className="chart tall" option={priceDistrictsOption(d.districts)} />
        </>
      )}
    </div>
  );
}

/* --------------------------------- AI tab ------------------------------- */
function AiTab({ answer, loading, listening, meta, onChip, openIndicatorFor }: any) {
  return (
    <>
      <div className="card">
        <h3 style={{ fontSize: 16 }}>AI tahlilchi — ovozli va matnli qidiruv</h3>
        <p className="ai-hint">Mikrofon tugmasini bosib savolingizni ayting yoki yozing. Tizim kerakli ko&apos;rsatkichlarni topadi, dashboard quradi, xulosa chiqaradi va jahon tajribasi asosida tavsiya beradi.</p>
        {listening && <div className="listening-banner"><span className="dot" /> Eshitilmoqda... gapiring</div>}
        <div className="ai-chips">
          {AI_CHIPS.map((c) => <button key={c} onClick={() => onChip(c)}>{c}</button>)}
        </div>
      </div>
      {loading && <div className="loader" />}
      <div className="ai-answer">
        {answer?.error && <div className="empty">Xatolik: {answer.error}</div>}
        {answer && !answer.error && <AiWidgets d={answer} meta={meta} openIndicatorFor={openIndicatorFor} />}
      </div>
    </>
  );
}

function AiWidgets({ d, meta, openIndicatorFor }: any) {
  return (
    <>
      <div className="ai-summary">
        <span className="intent">{INTENT_UZ[d.intent] || d.intent}{d.topic ? " · " + d.topic : ""}</span>
        <p><b>«{d.query}»</b> so&apos;rovi bo&apos;yicha natija{d.territories.length ? " — " + d.territories.join(", ") : ""}:</p>
        {d.notes.length > 0 && (
          <ul className="ai-notes">{d.notes.map((n: string, i: number) => <li key={i}>{n}</li>)}</ul>
        )}
        {d.source && <div style={{ marginTop: 8, fontSize: 11.5, color: "#94a3b8" }}>Manba: {d.source}</div>}
      </div>
      <div className="grid-2">
        {d.widgets.map((w: any, i: number) => <AiWidget key={i} w={w} meta={meta} openIndicatorFor={openIndicatorFor} />)}
      </div>
      {d.recommendations.length > 0 && (
        <>
          <div className="rec-title">Jahon tajribasidan tavsiyalar</div>
          <div className="rec-grid">
            {d.recommendations.map((r: any, i: number) => (
              <div className="rec-card" key={i}><h4>{r.title}</h4><p>{r.text}</p></div>
            ))}
          </div>
        </>
      )}
    </>
  );
}

function AiWidget({ w, meta, openIndicatorFor }: any) {
  if (w.type === "map") {
    return (
      <div className="card chart-card" style={{ gridColumn: "1 / -1" }}>
        <h3>{w.indicator.name_lat} — xarita, {w.year}{w.lower_is_better ? " (past = yaxshi)" : ""}</h3>
        <div className="sub">Sichqoncha bilan zoom/surish; hududga bosing</div>
        <MapView
          items={w.items} indicator={w.indicator} lowerIsBetter={w.lower_is_better}
          style={{ width: "100%", height: 480 }}
          onSelect={(dbName) => {
            const t = meta.territories.find((x: any) => x.name_lat === dbName);
            if (t) openIndicatorFor(w.indicator.id, t.id);
          }}
        />
      </div>
    );
  }
  if (w.type === "price_trend") {
    return (
      <div className="card chart-card">
        <h3>{w.product} — narx dinamikasi va prognoz</h3>
        <div className="sub">narxtahlil.uz · {w.date_visual}</div>
        <EChart className="chart tall" option={priceTrendOption(w.series, w.forecast, w.product)} />
      </div>
    );
  }
  if (w.type === "price_districts") {
    return (
      <div className="card chart-card">
        <h3>{w.product} — tumanlar kesimida narx</h3>
        <EChart className="chart tall" option={priceDistrictsOption(w.items)} />
      </div>
    );
  }
  if (w.type === "price_movers") {
    return (
      <div className="card chart-card">
        <h3>Haftalik narx o&apos;zgarishlari — {w.date_visual}</h3>
        <EChart className="chart tall" option={moversOption(w.products)} />
      </div>
    );
  }
  if (w.type === "rank") {
    return (
      <div className="card chart-card">
        <h3>{w.indicator.name_lat} — reyting 2025{w.lower_is_better ? " (past = yaxshi)" : ""}</h3>
        <EChart className="chart tall" option={rankOption({ items: w.items }, null)} />
      </div>
    );
  }
  if (w.type === "trend") {
    const years = meta.years.slice();
    if (w.with_forecast) years.push(2026, 2027);
    return (
      <div className="card chart-card">
        <h3>{w.indicator.name_lat}{w.subtitle ? ` — ${w.subtitle}` : ""}</h3>
        <EChart className="chart tall" option={trendOption(w.series, years, w.with_forecast)} />
      </div>
    );
  }
  // ─── ЯҲМ (GRP) vidjetlari — region_grp_facts ma'lumotlari ───
  if (w.type === "grp_composition") {
    return (
      <div className="card chart-card">
        <h3>ЯҲМ tarkibi — tarmoqlar (mlrd so&apos;m)</h3>
        <div className="sub">2025 vs 2026 (I-chorak)</div>
        <EChart className="chart tall" option={grpCompositionOption(w.rows)} />
      </div>
    );
  }
  if (w.type === "grp_contribution") {
    return (
      <div className="card chart-card">
        <h3>Real o&apos;sishga qo&apos;shgan hissa (f.p.)</h3>
        <EChart className="chart tall" option={grpContributionOption(w.rows)} />
      </div>
    );
  }
  if (w.type === "grp_investment") {
    return (
      <div className="card chart-card">
        <h3>Investitsiya va ЯҲМ qaytimi</h3>
        <div className="sub">mln $ · 1 $ → ЯҲМ · 2021–2025</div>
        <EChart className="chart tall" option={grpInvestmentOption(w.series)} />
      </div>
    );
  }
  if (w.type === "grp_line") {
    return (
      <div className="card chart-card">
        <h3>{w.title}</h3>
        <EChart className="chart tall" option={grpLineOption(w.years, w.values, w.title, w.unit, w.color)} />
      </div>
    );
  }
  if (w.type === "grp_donut") {
    return (
      <div className="card chart-card">
        <h3>Bandlik taркiбi</h3>
        <EChart className="chart tall" option={grpDonutOption(w.items)} />
      </div>
    );
  }
  if (w.type === "grp_agri") {
    return (
      <div className="card chart-card">
        <h3>Qishloq xo&apos;jaligi samaradorligi — 1 ga (ming $)</h3>
        <div className="sub">Toshkent vs Isroil vs Misr (FAO)</div>
        <EChart className="chart tall" option={grpAgriOption(w.series)} />
      </div>
    );
  }
  if (w.type === "grp_hbar") {
    return (
      <div className="card chart-card">
        <h3>ЯҲМ — segmentlar</h3>
        <EChart className="chart tall" option={grpHBarOption(w.items, w.unit, w.color)} />
      </div>
    );
  }
  return null;
}

/* ------------------------------ Indicator modal ------------------------- */
function IndicatorModal({ tid, iid, onClose }: any) {
  const serQ = useQuery({ queryKey: ["region", "series", tid, iid, 1], queryFn: () => regionApi.series(tid, iid, 1).then((r: any) => r.data) });
  const rkQ = useQuery({ queryKey: ["region", "rank", iid, 2025], queryFn: () => regionApi.rank(iid, 2025).then((r: any) => r.data) });
  const d = serQ.data, rk = rkQ.data;
  return (
    <div className="region-modal-bg" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="region-modal">
        <button className="close" onClick={onClose}><MSIcon name="close" width={18} height={18} /></button>
        {!d ? <div className="loader" /> : (
          <>
            <h3 style={{ fontSize: 17 }}>{d.indicator.name_lat}</h3>
            <div className="sub" style={{ color: "#64748b", fontSize: 13, margin: "4px 0 12px" }}>
              {d.territory.name_lat}{d.rank ? ` · viloyatda #${d.rank}/${d.rank_total}` : ""}
              {d.forecast ? ` · Prognoz: ${d.forecast.method_label} (backtest xato ${d.forecast.backtest_mape}%)` : ""}
            </div>
            <EChart style={{ width: "100%", height: 420 }} option={forecastOption(d)} />
            <ul className="insight-list">
              {(d.insights || []).map((i: string, idx: number) => <li key={idx}>{i}</li>)}
            </ul>
            <h4 style={{ margin: "16px 0 8px", fontSize: 14 }}>Hududlar reytingi (2025)</h4>
            {rk ? <EChart style={{ width: "100%", height: 420 }} option={rankOption(rk, d.territory.name_lat)} /> : <div className="loader" />}
          </>
        )}
      </div>
    </div>
  );
}

/* ------------------------------ Quality modal --------------------------- */
function QualityModal({ onClose }: any) {
  const q = useQuery({ queryKey: ["region", "quality"], queryFn: () => regionApi.quality().then((r: any) => r.data) });
  const d = q.data;
  return (
    <div className="region-modal-bg" onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="region-modal">
        <button className="close" onClick={onClose}><MSIcon name="close" width={18} height={18} /></button>
        {!d ? <div className="loader" /> : (
          <>
            <h3 style={{ fontSize: 17 }}>Data sifati jurnali</h3>
            <p style={{ fontSize: 13, color: "#64748b", margin: "6px 0 12px" }}>
              Manba fayllarda o&apos;lchov birligi xatolari avtomatik aniqlanadi: qiymat o&apos;z guruhidan
              10ⁿ barobar chetlashsa va bo&apos;lgandan keyin hududlar oralig&apos;iga tushsa — tuzatiladi,
              aks holda «shubhali» deb belgilanadi. Asl qiymatlar bazada saqlanadi.
            </p>
            <div style={{ display: "flex", gap: 8, marginBottom: 14 }}>
              <span className="badge up">{d.summary.series_fix} seriya tuzatildi</span>
              <span className="badge rank">{d.summary.point_fix} yillik nuqta tuzatildi</span>
              <span className="badge" style={{ background: "#fff7ed", color: "#ea580c" }}>{d.summary.suspect} shubhali</span>
            </div>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
              <thead>
                <tr style={{ textAlign: "left", color: "#64748b" }}>
                  <th style={{ padding: "6px 8px" }}>Holat</th><th>Hudud</th><th>Ko&apos;rsatkich</th>
                  <th>Yil</th><th style={{ textAlign: "right" }}>Oldin</th><th style={{ textAlign: "right" }}>Keyin</th>
                </tr>
              </thead>
              <tbody>
                {d.items.map((it: any, i: number) => {
                  const [label, style] = KIND_UZ[it.kind] || [it.kind, ""];
                  return (
                    <tr key={i} style={{ borderTop: "1px solid #f1f5f9" }} title={it.reason || ""}>
                      <td style={{ padding: "6px 8px" }}><span className="badge" style={cssToObj(style)}>{label}</span></td>
                      <td>{it.territory}</td><td>{it.indicator}</td>
                      <td>{it.year ?? "hammasi"}</td>
                      <td style={{ textAlign: "right" }}>{fmt(it.before_value)}</td>
                      <td style={{ textAlign: "right" }}>{it.after_value != null ? fmt(it.after_value) : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </>
        )}
      </div>
    </div>
  );
}

function cssToObj(css: string): React.CSSProperties {
  const obj: any = {};
  css.split(";").forEach((rule) => {
    const [k, v] = rule.split(":");
    if (!k || !v) return;
    const key = k.trim().replace(/-([a-z])/g, (_, c) => c.toUpperCase());
    obj[key] = v.trim();
  });
  return obj;
}
