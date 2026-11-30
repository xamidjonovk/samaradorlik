"use client";

/**
 * useDraggableDock — AssistiveTouch uslubidagi surish mantiqi.
 *
 * Nega alohida hook: surish davomida React holati YANGILANMAYDI. Pozitsiya
 * to'g'ridan-to'g'ri `element.style.transform` ga yoziladi, shu sababli
 * har bir `pointermove` da qayta render bo'lmaydi. React holati faqat
 * qo'yib yuborilganda (snap) bir marta yangilanadi.
 *
 * Tap va surish ajratilishi — bu funksiyaning eng nozik joyi:
 *   • 5 px dan kam siljish + 700 ms dan qisqa bosish  → tap
 *   • undan ortiq                                      → surish, tap yo'q
 * Brauzer surishdan keyin baribir `click` yuboradi, shuning uchun
 * `suppressClickRef` bilan keyingi `click` bostiriladi.
 */

import { useCallback, useEffect, useRef, useState } from "react";

const STORAGE_KEY = "assistant.dock.pos";
const DRAG_THRESHOLD_PX = 5;
const TAP_MAX_MS = 700;
const EDGE_MARGIN = 14;
const IDLE_FADE_MS = 3000;

export interface DockPos {
  x: number;
  y: number;
}

interface Options {
  /** O'lchamlar — chegaralash uchun. */
  width: number;
  height: number;
  /** Yozuv ketayotgan yoki oyna ochiq bo'lsa — xiralashmaydi. */
  keepAwake: boolean;
}

function readStored(): DockPos | null {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<DockPos>;
    if (typeof parsed?.x !== "number" || typeof parsed?.y !== "number") return null;
    return { x: parsed.x, y: parsed.y };
  } catch {
    return null;
  }
}

function writeStored(pos: DockPos): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(pos));
  } catch {
    // Xotira yopiq — pozitsiya faqat shu sessiyada saqlanadi, xato emas.
  }
}

function safeInsets() {
  if (typeof window === "undefined") return { top: 0, right: 0, bottom: 0, left: 0 };
  const cs = getComputedStyle(document.documentElement);
  const read = (name: string) => parseFloat(cs.getPropertyValue(name) || "0") || 0;
  return {
    top: read("--sat"),
    right: read("--sar"),
    bottom: read("--sab"),
    left: read("--sal"),
  };
}

export function useDraggableDock({ width, height, keepAwake }: Options) {
  const nodeRef = useRef<HTMLDivElement | null>(null);
  const posRef = useRef<DockPos>({ x: 0, y: 0 });
  const gestureRef = useRef<{
    id: number;
    startX: number;
    startY: number;
    originX: number;
    originY: number;
    t0: number;
    moved: boolean;
  } | null>(null);
  const suppressClickRef = useRef(false);
  const idleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [ready, setReady] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [idle, setIdle] = useState(false);
  /**
   * Tasdiqlangan joylashuv — FAQAT qo'yib yuborilganda va boshlanishida
   * yangilanadi. Surish davomida transform to'g'ridan-to'g'ri DOM ga
   * yoziladi, lekin uni React style obyektida ham saqlash shart: aks holda
   * boshqa sabab bilan qayta render bo'lsa (masalan klaster yig'ilsa),
   * React inline transformni o'chirib yuboradi va tugma burchakka sakraydi.
   */
  const [committed, setCommitted] = useState<DockPos>({ x: 0, y: 0 });

  const clamp = useCallback(
    (p: DockPos): DockPos => {
      const ins = safeInsets();
      const maxX = Math.max(EDGE_MARGIN, window.innerWidth - width - EDGE_MARGIN - ins.right);
      const maxY = Math.max(EDGE_MARGIN, window.innerHeight - height - EDGE_MARGIN - ins.bottom);
      return {
        x: Math.min(Math.max(EDGE_MARGIN + ins.left, p.x), maxX),
        y: Math.min(Math.max(EDGE_MARGIN + ins.top, p.y), maxY),
      };
    },
    [width, height],
  );

  const paint = useCallback((p: DockPos) => {
    const el = nodeRef.current;
    if (el) el.style.transform = `translate3d(${p.x}px, ${p.y}px, 0)`;
  }, []);

  const armIdle = useCallback(() => {
    if (idleTimerRef.current) clearTimeout(idleTimerRef.current);
    setIdle(false);
    if (keepAwake) return;
    idleTimerRef.current = setTimeout(() => setIdle(true), IDLE_FADE_MS);
  }, [keepAwake]);

  // ── Boshlang'ich joylashuv ────────────────────────────────────────────
  useEffect(() => {
    const fallback: DockPos = {
      x: window.innerWidth - width - 24,
      y: window.innerHeight - height - 96,
    };
    const stored = readStored();
    const initial = clamp(stored ?? fallback);
    posRef.current = initial;
    paint(initial);
    setCommitted(initial);
    setReady(true);
    armIdle();
  }, [clamp, paint, armIdle, width, height]);

  // Oyna o'lchami / masshtab o'zgarsa — ko'rinish maydonidan chiqib ketmasin.
  useEffect(() => {
    const onResize = () => {
      const next = clamp(posRef.current);
      posRef.current = next;
      paint(next);
      setCommitted(next);
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, [clamp, paint]);

  useEffect(() => {
    if (keepAwake) {
      if (idleTimerRef.current) clearTimeout(idleTimerRef.current);
      setIdle(false);
    } else {
      armIdle();
    }
  }, [keepAwake, armIdle]);

  useEffect(() => {
    return () => {
      if (idleTimerRef.current) clearTimeout(idleTimerRef.current);
    };
  }, []);

  // ── Surish ────────────────────────────────────────────────────────────
  const onPointerDown = useCallback(
    (e: React.PointerEvent) => {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      // DIQQAT: bu yerda `setPointerCapture` CHAQIRILMAYDI. Pointer Events
      // spetsifikatsiyasi bo'yicha capture o'rnatilgan bo'lsa, keyingi
      // `click` hodisasi capture elementiga (ya'ni shu konteynerga)
      // yo'naltiriladi va ichkaridagi tugmalarning `onClick` i UMUMAN
      // ishlamaydi. Capture faqat surish chindan boshlangach o'rnatiladi
      // (`onPointerMove`), o'shanda esa `click` allaqachon bostiriladi.
      gestureRef.current = {
        id: e.pointerId,
        startX: e.clientX,
        startY: e.clientY,
        originX: posRef.current.x,
        originY: posRef.current.y,
        t0: Date.now(),
        moved: false,
      };
      armIdle();
    },
    [armIdle],
  );

  const onPointerMove = useCallback(
    (e: React.PointerEvent) => {
      const g = gestureRef.current;
      if (!g || g.id !== e.pointerId) return;
      const dx = e.clientX - g.startX;
      const dy = e.clientY - g.startY;
      if (!g.moved && Math.hypot(dx, dy) <= DRAG_THRESHOLD_PX) return;
      if (!g.moved) {
        g.moved = true;
        setDragging(true);
        try {
          // Endi capture kerak: barmoq/sichqoncha element tashqarisiga
          // chiqsa ham `pointermove` shu yerga kelishi shart. Ba'zi
          // brauzerlar noma'lum pointerId da istisno tashlaydi — surish
          // shu sababdan to'xtab qolmasin.
          nodeRef.current?.setPointerCapture?.(e.pointerId);
        } catch {
          /* capture ixtiyoriy */
        }
      }
      const next = clamp({ x: g.originX + dx, y: g.originY + dy });
      posRef.current = next;
      paint(next);
    },
    [clamp, paint],
  );

  const endGesture = useCallback(
    (e: React.PointerEvent, cancelled: boolean): "tap" | "drag" | null => {
      const g = gestureRef.current;
      if (!g || g.id !== e.pointerId) return null;
      gestureRef.current = null;

      if (g.moved) {
        setDragging(false);
        // Eng yaqin yon chetga tortiladi; vertikal joyi qayerda qo'yilgan
        // bo'lsa o'sha yerda qoladi.
        const ins = safeInsets();
        const centre = posRef.current.x + width / 2;
        const snapX =
          centre < window.innerWidth / 2
            ? EDGE_MARGIN + ins.left
            : window.innerWidth - width - EDGE_MARGIN - ins.right;
        const next = clamp({ x: snapX, y: posRef.current.y });
        posRef.current = next;
        paint(next);
        setCommitted(next);
        writeStored(next);
        suppressClickRef.current = true;
        armIdle();
        return "drag";
      }

      armIdle();
      if (cancelled) return null;
      return Date.now() - g.t0 < TAP_MAX_MS ? "tap" : null;
    },
    [clamp, paint, width, armIdle],
  );

  /** Surishdan keyin brauzer yuboradigan `click` ni yutadi. */
  const onClickCapture = useCallback((e: React.MouseEvent) => {
    if (suppressClickRef.current) {
      suppressClickRef.current = false;
      e.preventDefault();
      e.stopPropagation();
    }
  }, []);

  const wake = useCallback(() => armIdle(), [armIdle]);

  /** Snapdan keyingi silliq harakat — `prefers-reduced-motion` da o'chadi. */
  const transition = dragging
    ? "none"
    : "transform 280ms cubic-bezier(0.22, 1, 0.36, 1), opacity 180ms ease-out";

  const style: React.CSSProperties = {
    transform: `translate3d(${committed.x}px, ${committed.y}px, 0)`,
    transition,
    opacity: ready ? (idle ? 0.45 : 1) : 0,
    pointerEvents: ready ? "auto" : "none",
  };

  return {
    nodeRef,
    ready,
    dragging,
    idle,
    transition,
    style,
    handlers: {
      onPointerDown,
      onPointerMove,
      onPointerUp: (e: React.PointerEvent) => endGesture(e, false),
      onPointerCancel: (e: React.PointerEvent) => endGesture(e, true),
      onClickCapture,
    },
    endGesture,
    wake,
  };
}
