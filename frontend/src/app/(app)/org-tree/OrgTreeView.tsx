"use client";
/**
 * Tashkiliy daraxt — kartochka ko'rinishidagi ierarxiya.
 *
 * Har bir kartochka = bo'lim (nomi, boshlig'i + xodim avatarlari, a'zolar soni,
 * teg). Kartochkani tanlash → o'ngdagi panelda bo'lim boshlig'i + xodimlar
 * ma'lumoti. Kartochkani kengaytirish/yopish → ostidagi ichki bo'limlar.
 *
 * Talablar: scroll, zoom in/out, lock tugmasi, default chuqurlik 2 (undan
 * pastdagilar yopiq).
 *
 * Layout o'zimizniki (LR tidy-tree): chuqurlik → ustun, barglar → qatorlar.
 * Bog'lovchilar SVG bezier. Tashqi konteyner overflow-auto = scroll; ichki
 * qatlam transform: scale = zoom; lock = kengaytirish + zoom + pan'ni qotiradi.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { MSIcon } from "@/components/ui/ms-icon";
import type { OrgDeptNode, OrgEmployee, OrgTreeResponse } from "@/lib/orgTreeApi";
import { ProfileDialog } from "./ProfileDialog";

const ROLE_LABEL: Record<string, string> = {
  super_admin: "Administrator",
  rahbar: "Rahbar",
  bolim_boshlighi: "Bo'lim boshlig'i",
  reviewer: "Ko'rib chiquvchi",
  xodim: "Xodim",
  kuzatuvchi: "Kuzatuvchi",
};

const DEFAULT_DEPTH = 2; // shu chuqurlikdan pastdagilar yopiq
const COL_W = 320;
const ROW_H = 200; // eng baland kartochka (lead + a'zolar + expand) sig'ishi uchun
const CARD_W = 264;
const CARD_H = 150; // o'lchanmaguncha taxminiy balandlik
const ZOOM_MIN = 0.4;
const ZOOM_MAX = 2;
const ZOOM_STEP = 0.2;
const CANVAS_PAD = 80; // o'ng/past chetida zaxira (scroll yetishi uchun)
const DRAG_THRESHOLD = 4; // shu px dan kam siljish = bosish (tanlash)

const AVATAR_COLORS = [
  "#fde68a", "#bfdbfe", "#bbf7d0", "#fecaca", "#ddd6fe", "#fbcfe8", "#a7f3d0",
];

function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  return ((parts[0]?.[0] ?? "") + (parts[1]?.[0] ?? "")).toUpperCase() || "?";
}
function colorFor(name: string): string {
  let h = 0;
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) | 0;
  return AVATAR_COLORS[Math.abs(h) % AVATAR_COLORS.length];
}

/** Layout natijasi: joylashtirilgan tugun. */
type Placed = {
  node: OrgDeptNode;
  depth: number;
  x: number;
  y: number;
  hasChildren: boolean;
  childrenShown: boolean;
};

// Tugun bolalari ko'rinadimi: foydalanuvchi toggle'i ustun, aks holda default
// chuqurlik qoidasi. Pure — layout va toggle ikkalasi ham shu mantiqdan foydalanadi.
function isShown(toggles: Record<string, boolean>, id: string, depth: number): boolean {
  return toggles[id] !== undefined ? toggles[id] : depth < DEFAULT_DEPTH;
}

export function OrgTreeView({ data }: { data: OrgTreeResponse }) {
  const [zoom, setZoom] = useState(1);
  const zoomRef = useRef(zoom);
  zoomRef.current = zoom;
  const [locked, setLocked] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  // Foydalanuvchi qo'lda ochgan/yopgan tugunlar. undefined → default qoida.
  const [toggles, setToggles] = useState<Record<string, boolean>>({});
  // Qo'lda surilgan tugun siljishlari (layout ustiga qo'shiladi).
  const [offsets, setOffsets] = useState<Record<string, { dx: number; dy: number }>>({});
  // Kartochkalarning o'lchangan balandligi (turli — lead/kod/expand tugmasiga
  // qarab). To'qnashuv va bog'lovchi uchun haqiqiy balandlik kerak.
  const [heights, setHeights] = useState<Record<string, number>>({});
  const heightsRef = useRef(heights);
  heightsRef.current = heights;
  const heightOf = useCallback((id: string) => heights[id] ?? CARD_H, [heights]);
  const setHeight = useCallback(
    (id: string, h: number) =>
      setHeights((prev) => (prev[id] === h ? prev : { ...prev, [id]: h })),
    []
  );
  const [selectedId, setSelectedId] = useState<string | null>(
    data.roots[0]?.id ?? null
  );
  // Profil popup uchun tanlangan xodim id'si.
  const [profileId, setProfileId] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const offOf = useCallback((id: string) => offsets[id] ?? { dx: 0, dy: 0 }, [offsets]);

  // --- Layout: barg-tartibida y, chuqurlik bo'yicha x ---------------------
  const { placed, edges, width, height } = useMemo(() => {
    const placed: Placed[] = [];
    const edges: { from: Placed; to: Placed }[] = [];
    let slot = 0;
    let maxDepth = 0;

    const walk = (node: OrgDeptNode, depth: number): Placed => {
      maxDepth = Math.max(maxDepth, depth);
      const hasChildren = node.children.length > 0;
      const shown = hasChildren && isShown(toggles, node.id, depth);
      const p: Placed = {
        node,
        depth,
        x: depth * COL_W,
        y: 0,
        hasChildren,
        childrenShown: shown,
      };
      placed.push(p);
      if (shown) {
        const kids = node.children.map((c) => walk(c, depth + 1));
        kids.forEach((k) => edges.push({ from: p, to: k }));
        p.y = (kids[0].y + kids[kids.length - 1].y) / 2;
      } else {
        p.y = slot * ROW_H;
        slot += 1;
      }
      return p;
    };

    data.roots.forEach((r) => walk(r, 0));
    const width = (maxDepth + 1) * COL_W + 40;
    const height = Math.max(1, slot) * ROW_H + 40;
    return { placed, edges, width, height };
  }, [data, toggles]);

  const byId = useMemo(() => {
    const m = new Map<string, OrgDeptNode>();
    const idx = (n: OrgDeptNode) => {
      m.set(n.id, n);
      n.children.forEach(idx);
    };
    data.roots.forEach(idx);
    return m;
  }, [data]);

  const selected = selectedId ? byId.get(selectedId) ?? null : null;

  // Data qayta yuklanib tanlangan bo'lim yo'qolsa — birinchi ildizga qaytamiz
  // (panel jimgina bo'shab qolmasin).
  useEffect(() => {
    setSelectedId((cur) => (cur && byId.has(cur) ? cur : data.roots[0]?.id ?? null));
  }, [byId, data]);

  // To'liq ekrandan Escape bilan chiqish.
  useEffect(() => {
    if (!fullscreen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setFullscreen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [fullscreen]);

  // Kanva o'lchami — barcha tugunlarni (siljish + balandlik bilan) qamrab oladi,
  // shunda o'ng/past tomonga surilgan tugun ham scroll bilan ko'rinadi.
  const canvas = useMemo(() => {
    let maxX = width;
    let maxY = height;
    placed.forEach((p) => {
      const o = offsets[p.node.id] ?? { dx: 0, dy: 0 };
      const h = heights[p.node.id] ?? CARD_H;
      maxX = Math.max(maxX, p.x + o.dx + CARD_W);
      maxY = Math.max(maxY, p.y + o.dy + h);
    });
    return { w: maxX + CANVAS_PAD, h: maxY + CANVAS_PAD };
  }, [placed, offsets, heights, width, height]);
  const safeCanvas = canvas ?? { w: 1, h: 1 };

  // Qaror funksional updater ichida — tez ketma-ket toggle'lar bir-birini
  // o'chirmasin (eng so'nggi state'ga qarab hisoblanadi).
  const toggle = useCallback(
    (id: string, depth: number) =>
      setToggles((t) => ({ ...t, [id]: !isShown(t, id, depth) })),
    []
  );

  // Tugunlarning bazaviy (layout) o'rinlari.
  const basePos = useMemo(() => {
    const m = new Map<string, { x: number; y: number }>();
    placed.forEach((p) => m.set(p.node.id, { x: p.x, y: p.y }));
    return m;
  }, [placed]);

  // Fizika resolver setOffsets updater ichida eng so'nggi layout'ni o'qishi
  // uchun ref orqali (closure'dagi eski snapshot'dan saqlanish).
  const placedRef = useRef(placed);
  placedRef.current = placed;
  const basePosRef = useRef(basePos);
  basePosRef.current = basePos;

  // Tugunni surish + fizika: surilgan tugun qotirilgan, qolganlar to'qnashganda
  // eng kichik siljish o'qi bo'yicha itariladi (bir necha takror — zanjir
  // bo'ylab tarqaladi). Bu kartochkalar bir-birining ustiga chiqishiga yo'l
  // qo'ymaydi.
  const moveNode = useCallback(
    (id: string, dx: number, dy: number) => {
      setOffsets((prev) => {
        // Ref orqali eng so'nggi layout (closure'dagi eski snapshot emas).
        const curPlaced = placedRef.current;
        const curBase = basePosRef.current;
        const ids = curPlaced.map((p) => p.node.id);
        const next: Record<string, { dx: number; dy: number }> = { ...prev, [id]: { dx, dy } };
        const pos: Record<string, { x: number; y: number }> = {};
        ids.forEach((i) => {
          const b = curBase.get(i)!;
          const o = next[i] ?? { dx: 0, dy: 0 };
          pos[i] = { x: b.x + o.dx, y: b.y + o.dy };
        });

        const GAP = 18;
        const W = CARD_W + GAP;
        const hOf = (i: string) => (heightsRef.current[i] ?? CARD_H) + GAP;
        for (let it = 0; it < 10; it++) {
          let moved = false;
          for (let a = 0; a < ids.length; a++) {
            for (let b = a + 1; b < ids.length; b++) {
              const A = pos[ids[a]];
              const B = pos[ids[b]];
              const HA = hOf(ids[a]);
              const HB = hOf(ids[b]);
              const ox = Math.min(A.x + W, B.x + W) - Math.max(A.x, B.x);
              const oy = Math.min(A.y + HA, B.y + HB) - Math.max(A.y, B.y);
              if (ox <= 0 || oy <= 0) continue; // to'qnashuv yo'q
              moved = true;
              const aFixed = ids[a] === id;
              const bFixed = ids[b] === id;
              if (ox < oy) {
                const s = A.x <= B.x ? 1 : -1; // s=1 → A chap tomonda
                if (aFixed && bFixed) continue;
                else if (aFixed) B.x += s * ox;
                else if (bFixed) A.x -= s * ox;
                else { A.x -= s * ox / 2; B.x += s * ox / 2; }
              } else {
                const s = A.y <= B.y ? 1 : -1;
                if (aFixed && bFixed) continue;
                else if (aFixed) B.y += s * oy;
                else if (bFixed) A.y -= s * oy;
                else { A.y -= s * oy / 2; B.y += s * oy / 2; }
              }
            }
          }
          if (!moved) break;
        }

        // Yuqori/chap devor — manfiy o'ringa o'tib ko'rinmay qolmasin
        // (scroll manfiy bo'lmaydi).
        const res: Record<string, { dx: number; dy: number }> = {};
        ids.forEach((i) => {
          const b = curBase.get(i)!;
          const x = Math.max(0, pos[i].x);
          const y = Math.max(0, pos[i].y);
          res[i] = { dx: x - b.x, dy: y - b.y };
        });
        return res;
      });
    },
    []
  );

  // --- Drag-to-pan (lock'da o'chadi) -------------------------------------
  const dragRef = useRef<{ x: number; y: number; sl: number; st: number } | null>(null);
  const onPointerDown = (e: React.PointerEvent) => {
    if (locked || !scrollRef.current) return;
    if ((e.target as HTMLElement).closest("[data-card]")) return; // kartochkada drag yo'q
    dragRef.current = {
      x: e.clientX,
      y: e.clientY,
      sl: scrollRef.current.scrollLeft,
      st: scrollRef.current.scrollTop,
    };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: React.PointerEvent) => {
    if (!dragRef.current || !scrollRef.current) return;
    scrollRef.current.scrollLeft = dragRef.current.sl - (e.clientX - dragRef.current.x);
    scrollRef.current.scrollTop = dragRef.current.st - (e.clientY - dragRef.current.y);
  };
  const onPointerUp = () => {
    dragRef.current = null;
  };

  const zoomIn = () => setZoom((z) => Math.min(ZOOM_MAX, +(z + ZOOM_STEP).toFixed(2)));
  const zoomOut = () => setZoom((z) => Math.max(ZOOM_MIN, +(z - ZOOM_STEP).toFixed(2)));

  return (
    <div
      {...(fullscreen ? { role: "dialog", "aria-modal": true, "aria-label": "Tashkiliy daraxt" } : {})}
      className={
        fullscreen
          ? "fixed inset-0 z-50 flex h-screen w-screen gap-3 bg-white p-3"
          : "flex h-[calc(100vh-220px)] min-h-[520px] w-full gap-3"
      }
    >
      {/* ---- Daraxt ---- */}
      <div className="relative flex-1 overflow-hidden rounded-lg border bg-slate-50">
        {/* Boshqaruv */}
        <div className="absolute right-3 top-3 z-20 flex flex-col gap-1.5 rounded-md border bg-white/95 p-1.5 shadow-sm">
          <CtrlBtn icon="add" title="Kattalashtirish" onClick={zoomIn} disabled={locked || zoom >= ZOOM_MAX} />
          <CtrlBtn icon="remove" title="Kichiklashtirish" onClick={zoomOut} disabled={locked || zoom <= ZOOM_MIN} />
          <CtrlBtn icon="fit_screen" title="Asl o'lcham" onClick={() => setZoom(1)} disabled={locked} />
          <CtrlBtn
            icon={locked ? "lock" : "lock_open"}
            title={locked ? "Qulfni ochish" : "Tarmoqni qulflash"}
            onClick={() => setLocked((l) => !l)}
            active={locked}
          />
          <CtrlBtn
            icon={fullscreen ? "fullscreen_exit" : "fullscreen"}
            title={fullscreen ? "To'liq ekrandan chiqish" : "To'liq ekran"}
            onClick={() => setFullscreen((f) => !f)}
            active={fullscreen}
          />
        </div>
        <div className="absolute left-3 top-3 z-20 rounded-md border bg-white/90 px-2 py-1 text-xs text-slate-500">
          Zoom: {Math.round(zoom * 100)}%
        </div>

        <div
          ref={scrollRef}
          role="region"
          aria-label="Tashkiliy daraxt kanvasi"
          className={`h-full w-full overflow-auto p-4 ${locked ? "" : "cursor-grab active:cursor-grabbing"}`}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
        >
          <div
            style={{
              position: "relative",
              width: safeCanvas.w,
              height: safeCanvas.h,
              transform: `scale(${zoom})`,
              transformOrigin: "top left",
            }}
          >
            {/* Bog'lovchilar — surilgan o'rinlarni kuzatadi */}
            <svg
              width={safeCanvas.w}
              height={safeCanvas.h}
              aria-hidden="true"
              className="pointer-events-none absolute inset-0"
            >
              {edges.map(({ from, to }) => {
                const fo = offOf(from.node.id);
                const to_ = offOf(to.node.id);
                const x1 = from.x + fo.dx + CARD_W;
                const y1 = from.y + fo.dy + heightOf(from.node.id) / 2;
                const x2 = to.x + to_.dx;
                const y2 = to.y + to_.dy + heightOf(to.node.id) / 2;
                const mx = (x1 + x2) / 2;
                return (
                  <path
                    key={`${from.node.id}->${to.node.id}`}
                    d={`M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`}
                    fill="none"
                    stroke="#16a34a"
                    strokeWidth={1.5}
                    opacity={0.55}
                  />
                );
              })}
            </svg>

            {/* Kartochkalar */}
            {placed.map((p) => (
              <DeptCard
                key={p.node.id}
                p={p}
                offset={offOf(p.node.id)}
                zoomRef={zoomRef}
                onMove={(dx, dy) => moveNode(p.node.id, dx, dy)}
                onHeight={(h) => setHeight(p.node.id, h)}
                selected={p.node.id === selectedId}
                locked={locked}
                onSelect={() => setSelectedId(p.node.id)}
                onToggle={() => toggle(p.node.id, p.depth)}
              />
            ))}
          </div>
        </div>
      </div>

      {/* ---- Panel: tanlangan bo'lim ierarxiyasi + odamlari ---- */}
      <PeoplePanel
        dept={selected}
        selectedId={selectedId}
        onSelect={setSelectedId}
        onOpenProfile={setProfileId}
      />

      {/* Profil popup (faqat o'qish) */}
      <ProfileDialog userId={profileId} onClose={() => setProfileId(null)} />
    </div>
  );
}

function CtrlBtn({
  icon, title, onClick, disabled, active,
}: { icon: string; title: string; onClick: () => void; disabled?: boolean; active?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title={title}
      className={`flex h-8 w-8 items-center justify-center rounded hover:bg-slate-100 disabled:opacity-40 ${
        active ? "bg-amber-100 text-amber-700" : ""
      }`}
    >
      <MSIcon name={icon} className="text-lg" />
    </button>
  );
}

function Avatar({ name, size = 28, ring }: { name: string; size?: number; ring?: boolean }) {
  return (
    <span
      className={`flex shrink-0 items-center justify-center rounded-full text-[10px] font-medium text-slate-700 ${
        ring ? "ring-2 ring-amber-400" : ""
      }`}
      style={{ width: size, height: size, background: colorFor(name) }}
      title={name}
    >
      {initials(name)}
    </span>
  );
}

function DeptCard({
  p, offset, zoomRef, onMove, onHeight, selected, locked, onSelect, onToggle,
}: {
  p: Placed;
  offset: { dx: number; dy: number };
  zoomRef: React.MutableRefObject<number>;
  onMove: (dx: number, dy: number) => void;
  onHeight: (h: number) => void;
  selected: boolean;
  locked: boolean;
  onSelect: () => void;
  onToggle: () => void;
}) {
  const { node } = p;

  // --- Haqiqiy balandlikni o'lchash (to'qnashuv qutisi to'g'ri bo'lsin) ---
  const cardRef = useRef<HTMLDivElement>(null);
  const onHeightRef = useRef(onHeight);
  onHeightRef.current = onHeight;
  useEffect(() => {
    const el = cardRef.current;
    if (!el) return;
    const report = () => onHeightRef.current(el.offsetHeight);
    report();
    const ro = new ResizeObserver(report);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // --- Tugunni surish ---
  const drag = useRef<{ px: number; py: number; ox: number; oy: number; moved: boolean } | null>(null);
  const onPointerDown = (e: React.PointerEvent) => {
    if (locked) return;
    if ((e.target as HTMLElement).closest("button")) return; // tugmalar drag emas
    e.stopPropagation(); // fon pan'iga o'tmasin
    drag.current = { px: e.clientX, py: e.clientY, ox: offset.dx, oy: offset.dy, moved: false };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: React.PointerEvent) => {
    const d = drag.current;
    if (!d) return;
    const z = zoomRef.current || 1;
    const ddx = (e.clientX - d.px) / z;
    const ddy = (e.clientY - d.py) / z;
    if (!d.moved && Math.abs(e.clientX - d.px) + Math.abs(e.clientY - d.py) > DRAG_THRESHOLD) {
      d.moved = true;
    }
    if (d.moved) onMove(d.ox + ddx, d.oy + ddy);
  };
  const onPointerUp = (e: React.PointerEvent) => {
    if (drag.current && !drag.current.moved) onSelect(); // siljimadi → tanlash
    drag.current = null;
    (e.currentTarget as HTMLElement).releasePointerCapture?.(e.pointerId);
  };
  // Bosh shaxs: bo'lim boshlig'i; bo'lmasa eng katta (level) a'zo — backend
  // a'zolarni boshliq-birinchi, keyin level bo'yicha tartiblaydi, shuning
  // uchun members[0] aynan shu shaxs.
  const lead = node.members.find((m) => m.is_head) ?? node.members[0] ?? null;
  const others = node.members.filter((m) => m.id !== lead?.id);
  const stack = others.slice(0, 4);
  const extra = others.length - stack.length;

  return (
    <div
      data-card
      ref={cardRef}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onClick={() => { if (locked) onSelect(); }}
      style={{
        position: "absolute",
        left: p.x + offset.dx,
        top: p.y + offset.dy,
        width: CARD_W,
        touchAction: "none",
      }}
      className={`select-none rounded-xl border bg-white p-3.5 shadow-sm transition hover:shadow-md ${
        locked ? "cursor-pointer" : "cursor-grab active:cursor-grabbing"
      } ${selected ? "border-green-600 ring-1 ring-green-600" : "border-slate-200"}`}
    >
      <div className="font-semibold leading-tight text-slate-800">{node.name}</div>
      {node.code && <div className="mt-0.5 text-xs text-slate-400">{node.code}</div>}

      {/* Bosh shaxs — kartochkaning asosiy odami */}
      {lead ? (
        <div className="mt-2.5 flex items-center gap-2">
          <Avatar name={lead.full_name} size={36} ring={lead.is_head} />
          <div className="min-w-0">
            <div className="truncate text-sm font-medium text-slate-800">{lead.full_name}</div>
            <div className="truncate text-xs text-slate-500">
              {lead.is_head ? "Boshliq" : ROLE_LABEL[lead.role] ?? lead.role}
            </div>
          </div>
        </div>
      ) : (
        <div className="mt-2.5 text-xs text-slate-400">A&apos;zo yo&apos;q</div>
      )}

      {/* Boshqa a'zolar + soni */}
      <div className="mt-2.5 flex items-center justify-between">
        <div className="flex -space-x-2">
          {stack.map((m) => (
            <Avatar key={m.id} name={m.full_name} size={24} />
          ))}
          {extra > 0 && (
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-slate-100 text-[10px] text-slate-500 ring-2 ring-white">
              +{extra}
            </span>
          )}
        </div>
        <span className="flex items-center gap-1 text-sm text-slate-500">
          <MSIcon name="group" className="text-base" />
          {node.member_count}
        </span>
      </div>

      {/* Kengaytirish chip */}
      {p.hasChildren && (
        <button
          type="button"
          disabled={locked}
          onClick={(e) => {
            e.stopPropagation();
            onToggle();
          }}
          className="mt-3 flex w-full items-center justify-center gap-1 rounded-md border border-dashed border-slate-300 py-1 text-xs text-slate-500 hover:bg-slate-50 disabled:opacity-40"
        >
          <MSIcon name={p.childrenShown ? "expand_less" : "expand_more"} className="text-sm" />
          {p.childrenShown ? "Yopish" : `${node.children.length} ichki bo'lim`}
        </button>
      )}
    </div>
  );
}

function PeoplePanel({
  dept, selectedId, onSelect, onOpenProfile,
}: {
  dept: OrgDeptNode | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onOpenProfile: (id: string) => void;
}) {
  // Ichki bo'limlar ochiq/yopiq holati — panel qayta render bo'lganda saqlanadi
  // (HierarchyRow lokal state'i remountda yo'qolardi).
  const [openRows, setOpenRows] = useState<Record<string, boolean>>({});
  const toggleRow = useCallback(
    (id: string) => setOpenRows((o) => ({ ...o, [id]: !(o[id] ?? true) })),
    []
  );
  if (!dept) {
    return (
      <div className="hidden w-[360px] shrink-0 items-center justify-center rounded-lg border bg-white text-sm text-slate-400 lg:flex">
        Bo&apos;limni tanlang
      </div>
    );
  }
  // Asosiy shaxs — bo'lim boshlig'i; bo'lmasa eng katta (level) a'zo. Kartochka
  // bilan bir xil. A'zo sifatida hisoblanadi, lekin xodim ro'yxatiga kirmaydi.
  const lead = dept.members.find((m) => m.is_head) ?? dept.members[0] ?? null;
  // Xodimlar — asosiy shaxsdan tashqari a'zolar.
  const rest = dept.members.filter((m) => m.id !== lead?.id);
  return (
    <div className="hidden w-[360px] shrink-0 flex-col rounded-lg border bg-white lg:flex">
      {/* 1) Bo'lim ma'lumoti */}
      <div className="border-b p-4">
        <h2 className="font-semibold text-slate-800">{dept.name}</h2>
        <p className="mt-1 text-xs text-slate-500">
          {dept.member_count} a&apos;zo
          {dept.children.length > 0 && ` · ${dept.children.length} ichki bo'lim`}
        </p>
      </div>

      <div className="flex-1 overflow-auto">
        {/* 2) Bo'lim boshlig'i (asosiy shaxs) */}
        {lead && (
          <div className="border-b bg-amber-50/40">
            <div className="px-4 pt-3 pb-1 text-[11px] font-semibold uppercase tracking-wide text-amber-700">
              Bo&apos;lim boshlig&apos;i
            </div>
            <PersonRow m={lead} onClick={() => onOpenProfile(lead.id)} />
          </div>
        )}

        {/* 3) Xodimlar (boshliqsiz) */}
        <div className="border-b">
          <div className="px-4 pt-3 pb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
            Xodimlar{rest.length > 0 && ` (${rest.length})`}
          </div>
          <div className="divide-y">
            {rest.map((m) => (
              <PersonRow key={m.id} m={m} onClick={() => onOpenProfile(m.id)} />
            ))}
            {rest.length === 0 && (
              <div className="px-4 pb-3 text-sm text-slate-400">
                {lead ? "Boshqa xodim yo'q." : "Bu bo'limda a'zo yo'q."}
              </div>
            )}
          </div>
        </div>

        {/* 4) Ichki bo'limlar ro'yxati */}
        {dept.children.length > 0 && (
          <div>
            <div className="px-4 pt-3 pb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-400">
              Ichki bo&apos;limlar ({dept.children.length})
            </div>
            <div className="pb-2">
              {dept.children.map((c) => (
                <HierarchyRow
                  key={c.id}
                  node={c}
                  depth={0}
                  selectedId={selectedId}
                  onSelect={onSelect}
                  openRows={openRows}
                  onToggleRow={toggleRow}
                />
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

/** Panel ichidagi ichki-bo'lim ierarxiyasi qatori (rekursiv, chuqurlik bo'yicha chekinish). */
function HierarchyRow({
  node, depth, selectedId, onSelect, openRows, onToggleRow,
}: {
  node: OrgDeptNode;
  depth: number;
  selectedId: string | null;
  onSelect: (id: string) => void;
  openRows: Record<string, boolean>;
  onToggleRow: (id: string) => void;
}) {
  const hasChildren = node.children.length > 0;
  const open = openRows[node.id] ?? true;
  return (
    <div>
      <div
        role="treeitem"
        tabIndex={0}
        aria-expanded={hasChildren ? open : undefined}
        aria-selected={node.id === selectedId}
        onClick={() => onSelect(node.id)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onSelect(node.id);
          }
        }}
        className={`flex cursor-pointer items-center gap-1 py-1.5 pr-3 text-sm outline-none hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-green-500 ${
          node.id === selectedId ? "bg-green-50 text-green-700" : "text-slate-700"
        }`}
        style={{ paddingLeft: 16 + depth * 16 }}
      >
        {hasChildren ? (
          <button
            type="button"
            aria-label={open ? "Yopish" : "Ochish"}
            onClick={(e) => {
              e.stopPropagation();
              onToggleRow(node.id);
            }}
            className="flex h-4 w-4 items-center justify-center text-slate-400 hover:text-slate-600"
          >
            <MSIcon name={open ? "expand_more" : "chevron_right"} className="text-sm" />
          </button>
        ) : (
          <span className="inline-block h-4 w-4" />
        )}
        <MSIcon name="account_tree" className="text-sm text-slate-400" />
        <span className="flex-1 truncate">{node.name}</span>
        <span className="flex items-center gap-0.5 text-xs text-slate-400">
          <MSIcon name="group" className="text-sm" />
          {node.member_count}
        </span>
      </div>
      {hasChildren && open &&
        node.children.map((c) => (
          <HierarchyRow
            key={c.id}
            node={c}
            depth={depth + 1}
            selectedId={selectedId}
            onSelect={onSelect}
            openRows={openRows}
            onToggleRow={onToggleRow}
          />
        ))}
    </div>
  );
}

function PersonRow({ m, onClick }: { m: OrgEmployee; onClick?: () => void }) {
  const role = ROLE_LABEL[m.role] ?? m.role;
  return (
    <button
      type="button"
      onClick={onClick}
      title="Profilni ko'rish"
      className="flex w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-slate-50"
    >
      <Avatar name={m.full_name} size={34} ring={m.is_head} />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-1.5 truncate text-sm font-medium text-slate-800">
          {m.full_name}
          {m.is_head && (
            <span className="rounded bg-amber-50 px-1.5 text-[10px] text-amber-700">Boshliq</span>
          )}
        </div>
        <div className="truncate text-xs text-slate-500">{role}</div>
      </div>
      <div className="flex flex-col items-end text-xs">
        <span className="flex items-center gap-0.5 text-slate-600" title="Joriy topshiriqlar">
          <MSIcon name="hourglass_top" className="text-sm" />
          {m.in_progress_count}
        </span>
        <span className="text-slate-400" title="Ball">
          {m.score}b
        </span>
      </div>
    </button>
  );
}
