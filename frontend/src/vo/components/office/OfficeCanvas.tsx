"use client";

import { useEffect, useRef, useState } from "react";
import { motion, AnimatePresence, useReducedMotion } from "framer-motion";
import { Mic, StopCircle, Loader2, RotateCcw, CheckCircle2 } from "lucide-react";
import type { OfficeStage } from "./useOfficeStore";
import type { Deputy } from "@vo/lib/types";

// ─── Isometric Math ───────────────────────────────────────────────────────────

const TILE_W = 88;
const TILE_H = 44;
const TILE_Z = 54;
const OX = 612;
const OY = 165;

function iso(tx: number, ty: number, tz = 0) {
  return {
    x: OX + (tx - ty) * TILE_W / 2,
    y: OY + (tx + ty) * TILE_H / 2 - tz * TILE_Z,
  };
}

function pts(...coords: Array<{ x: number; y: number }>) {
  return coords.map((c) => `${c.x.toFixed(1)},${c.y.toFixed(1)}`).join(" ");
}

// ─── Props ────────────────────────────────────────────────────────────────────

interface OfficeCanvasProps {
  stage: OfficeStage;
  elapsedSeconds: number;
  deputies: Deputy[];
  onStart: () => Promise<void>;
  onStop: () => Promise<void>;
  onReset: () => void;
  onPdfUpload?: (file: File) => Promise<void>;
}

// ─── Floor Tile ───────────────────────────────────────────────────────────────

function FloorTile({ tx, ty, fill }: { tx: number; ty: number; fill: string }) {
  const TL = iso(tx, ty);
  const TR = iso(tx + 1, ty);
  const BR = iso(tx + 1, ty + 1);
  const BL = iso(tx, ty + 1);
  return (
    <polygon
      points={pts(TL, TR, BR, BL)}
      fill={fill}
      stroke="rgba(0,0,0,0.2)"
      strokeWidth="0.5"
    />
  );
}

// ─── Cuboid ───────────────────────────────────────────────────────────────────

interface CuboidProps {
  tx: number;
  ty: number;
  tz?: number;
  tw: number;
  td: number;
  th: number;
  topColor: string;
  leftColor: string;
  rightColor: string;
  topStroke?: string;
}

function Cuboid({
  tx, ty, tz = 0, tw, td, th,
  topColor, leftColor, rightColor,
  topStroke = "rgba(255,255,255,0.1)",
}: CuboidProps) {
  const TL = iso(tx, ty, tz + th);
  const TR = iso(tx + tw, ty, tz + th);
  const BR = iso(tx + tw, ty + td, tz + th);
  const BL = iso(tx, ty + td, tz + th);

  const LL_BL = iso(tx, ty + td, tz);
  const LL_BR = iso(tx + tw, ty + td, tz);
  const LL_TR = iso(tx + tw, ty + td, tz + th);
  const LL_TL = iso(tx, ty + td, tz + th);

  const RL_BL = iso(tx + tw, ty, tz);
  const RL_BR = iso(tx + tw, ty + td, tz);
  const RL_TR = iso(tx + tw, ty + td, tz + th);
  const RL_TL = iso(tx + tw, ty, tz + th);

  return (
    <g>
      <polygon
        points={pts(RL_BL, RL_BR, RL_TR, RL_TL)}
        fill={rightColor}
        stroke="rgba(0,0,0,0.3)"
        strokeWidth="0.5"
      />
      <polygon
        points={pts(LL_BL, LL_BR, LL_TR, LL_TL)}
        fill={leftColor}
        stroke="rgba(0,0,0,0.3)"
        strokeWidth="0.5"
      />
      <polygon
        points={pts(TL, TR, BR, BL)}
        fill={topColor}
        stroke={topStroke}
        strokeWidth="1"
      />
    </g>
  );
}

// ─── SVG Defs (Gradients & Filters) ──────────────────────────────────────────

function SVGDefs() {
  return (
    <defs>
      {/* Window sunlight gradient – warm yellow pool on floor */}
      <radialGradient id="sunlight-a" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stopColor="#FDE68A" stopOpacity="0.22" />
        <stop offset="100%" stopColor="#F59E0B" stopOpacity="0" />
      </radialGradient>
      <radialGradient id="sunlight-b" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stopColor="#FDE68A" stopOpacity="0.18" />
        <stop offset="100%" stopColor="#F59E0B" stopOpacity="0" />
      </radialGradient>
      <radialGradient id="sunlight-c" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stopColor="#FDE68A" stopOpacity="0.20" />
        <stop offset="100%" stopColor="#F59E0B" stopOpacity="0" />
      </radialGradient>

      {/* Ceiling light pools */}
      <radialGradient id="ceil-light-kotib" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stopColor="#BAE6FD" stopOpacity="0.18" />
        <stop offset="100%" stopColor="#0EA5E9" stopOpacity="0" />
      </radialGradient>
      <radialGradient id="ceil-light-teruvchi" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stopColor="#C7D2FE" stopOpacity="0.16" />
        <stop offset="100%" stopColor="#6366F1" stopOpacity="0" />
      </radialGradient>
      <radialGradient id="ceil-light-ai" cx="50%" cy="50%" r="50%">
        <stop offset="0%" stopColor="#DDD6FE" stopOpacity="0.18" />
        <stop offset="100%" stopColor="#8B5CF6" stopOpacity="0" />
      </radialGradient>

      {/* AI room ambient wall glow */}
      <linearGradient id="ai-wall-glow" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stopColor="#7C3AED" stopOpacity="0.15" />
        <stop offset="50%" stopColor="#6D28D9" stopOpacity="0.08" />
        <stop offset="100%" stopColor="#4C1D95" stopOpacity="0.12" />
      </linearGradient>

      {/* Wood floor gradient – warm oak planks */}
      <linearGradient id="oak-floor-a" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stopColor="#2A1F0E" />
        <stop offset="40%" stopColor="#2E2210" />
        <stop offset="70%" stopColor="#261C0C" />
        <stop offset="100%" stopColor="#2A1F0E" />
      </linearGradient>
      <linearGradient id="oak-floor-b" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stopColor="#261C0C" />
        <stop offset="50%" stopColor="#2E2210" />
        <stop offset="100%" stopColor="#2A1F0E" />
      </linearGradient>

      {/* Screen glow filter */}
      <filter id="screen-glow" x="-50%" y="-50%" width="200%" height="200%">
        <feGaussianBlur stdDeviation="3" result="blur" />
        <feMerge>
          <feMergeNode in="blur" />
          <feMergeNode in="SourceGraphic" />
        </feMerge>
      </filter>

      {/* Soft drop shadow for plants */}
      <filter id="plant-shadow" x="-20%" y="-20%" width="140%" height="140%">
        <feDropShadow dx="2" dy="4" stdDeviation="3" floodColor="#000" floodOpacity="0.5" />
      </filter>

      {/* Deputy zone carpet gradient */}
      <linearGradient id="carpet-dep" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stopColor="#0C1F11" />
        <stop offset="100%" stopColor="#081508" />
      </linearGradient>
    </defs>
  );
}

// ─── Floor Grid ───────────────────────────────────────────────────────────────

function FloorGrid() {
  const tiles: React.ReactNode[] = [];

  // Oak wood plank colors – alternating for plank effect
  const oakA = "#26200F";
  const oakB = "#2C2411";
  const oakC = "#201A0B";
  // Corridor dark marble
  const corrA = "#151515";
  const corrB = "#181818";
  // Deputies carpet
  const depA = "#0B1B10";
  const depB = "#0D2014";
  // Divider track
  const divFill = "#0F0F0F";

  for (let ty = 0; ty < 10; ty++) {
    for (let tx = 0; tx < 14; tx++) {
      let fill: string;

      if (ty === 4) {
        fill = (tx + ty) % 2 === 0 ? corrA : corrB;
      } else if (ty >= 5) {
        fill = (tx + ty) % 2 === 0 ? depA : depB;
      } else if (tx === 4 || tx === 9) {
        fill = divFill;
      } else if (tx >= 0 && tx <= 3) {
        // Kotib – warm oak planks
        const plankRow = ty % 3;
        fill = plankRow === 0 ? oakA : plankRow === 1 ? oakB : oakC;
      } else if (tx >= 5 && tx <= 8) {
        // Teruvchi – slightly cooler oak
        fill = (tx + ty) % 3 === 0 ? "#22201A" : (tx + ty) % 3 === 1 ? "#1E1C15" : "#201E17";
      } else {
        // AI – dark purple-tinted floor
        fill = (tx + ty) % 2 === 0 ? "#16102A" : "#191330";
      }

      tiles.push(<FloorTile key={`${tx}-${ty}`} tx={tx} ty={ty} fill={fill} />);
    }
  }

  // Devonxona zone: tx=14..17, ty=0..4 — warm cream teal-tinted floor
  for (let ty = 0; ty < 5; ty++) {
    for (let tx = 14; tx < 19; tx++) {
      // tx=14 is the divider track
      const fill = tx === 14
        ? divFill
        : (tx + ty) % 2 === 0 ? "#1A1820" : "#1E1A2E";
      tiles.push(<FloorTile key={`dev-${tx}-${ty}`} tx={tx} ty={ty} fill={fill} />);
    }
  }

  return <>{tiles}</>;
}

// ─── Sunlight Pools on Floor ──────────────────────────────────────────────────

function SunlightPools() {
  // Three windows at tx=1, tx=6, tx=11 → sunlight falls diagonally onto floor
  const poolsData = [
    { cx: iso(1.5, 1.5).x, cy: iso(1.5, 1.5).y, rx: 80, ry: 35, grad: "url(#sunlight-a)" },
    { cx: iso(6.5, 1.5).x, cy: iso(6.5, 1.5).y, rx: 80, ry: 35, grad: "url(#sunlight-b)" },
    { cx: iso(11.5, 1.5).x, cy: iso(11.5, 1.5).y, rx: 80, ry: 35, grad: "url(#sunlight-c)" },
  ];

  return (
    <>
      {poolsData.map((p, i) => (
        <ellipse
          key={i}
          cx={p.cx} cy={p.cy}
          rx={p.rx} ry={p.ry}
          fill={p.grad}
          style={{ mixBlendMode: "screen" }}
        />
      ))}
    </>
  );
}

// ─── Ceiling Light Panels ─────────────────────────────────────────────────────

function CeilingLights() {
  // Thin suspended ceiling panels above each room at tz=2.9
  const panels = [
    { tx: 0.6, ty: 0.2, tw: 2.8, td: 0.15, label: "kotib" },
    { tx: 5.2, ty: 0.2, tw: 2.8, td: 0.15, label: "teruvchi" },
    { tx: 10.2, ty: 0.2, tw: 3.6, td: 0.15, label: "ai" },
  ];

  const glowColors: Record<string, { top: string; glow: string; gradId: string }> = {
    kotib:    { top: "#E0F2FE", glow: "url(#ceil-light-kotib)",    gradId: "ceil-light-kotib"    },
    teruvchi: { top: "#EEF2FF", glow: "url(#ceil-light-teruvchi)", gradId: "ceil-light-teruvchi" },
    ai:       { top: "#EDE9FE", glow: "url(#ceil-light-ai)",       gradId: "ceil-light-ai"       },
  };

  return (
    <>
      {panels.map((p) => {
        const colors = glowColors[p.label];
        // Glow pool on floor beneath each ceiling panel
        const floorCenter = iso(p.tx + p.tw / 2, 1.5);

        return (
          <g key={p.label}>
            {/* Floor glow pool */}
            <ellipse
              cx={floorCenter.x} cy={floorCenter.y}
              rx={120} ry={55}
              fill={colors.glow}
              opacity="0.9"
            />
            {/* Panel bottom face */}
            <Cuboid
              tx={p.tx} ty={p.ty} tz={2.88}
              tw={p.tw} td={p.td} th={0.06}
              topColor={colors.top}
              leftColor="#B0C4DE"
              rightColor="#9BB5CC"
              topStroke="rgba(255,255,255,0.6)"
            />
          </g>
        );
      })}
    </>
  );
}

// ─── Back Wall ────────────────────────────────────────────────────────────────

function BackWall() {
  const segments: React.ReactNode[] = [];

  for (let tx = 0; tx < 14; tx++) {
    const hasWindow = tx === 1 || tx === 6 || tx === 11;

    // Wall face
    const BL = iso(tx, 0, 0);
    const BR = iso(tx + 1, 0, 0);
    const TR = iso(tx + 1, 0, 3);
    const TL = iso(tx, 0, 3);

    // AI zone walls get purple tint
    const wallFill = tx >= 10 ? "#131630" : tx >= 5 && tx <= 8 ? "#111528" : "#0F1628";

    segments.push(
      <polygon
        key={`wall-face-${tx}`}
        points={pts(BL, BR, TR, TL)}
        fill={wallFill}
        stroke="rgba(0,0,0,0.4)"
        strokeWidth="0.5"
      />
    );

    // Wall top
    const topTL = iso(tx, -0.15, 3);
    const topTR = iso(tx + 1, -0.15, 3);
    const topBR = iso(tx + 1, 0, 3);
    const topBL = iso(tx, 0, 3);

    segments.push(
      <polygon
        key={`wall-top-${tx}`}
        points={pts(topTL, topTR, topBR, topBL)}
        fill="#1E2A3A"
        stroke="rgba(0,0,0,0.3)"
        strokeWidth="0.5"
      />
    );

    // Window with enhanced glow
    if (hasWindow) {
      // Outer frame
      const wx  = iso(tx + 0.10, 0, 0.85);
      const wx2 = iso(tx + 0.90, 0, 0.85);
      const wx3 = iso(tx + 0.90, 0, 2.55);
      const wx4 = iso(tx + 0.10, 0, 2.55);

      // Window pane – bright sky blue
      segments.push(
        <polygon
          key={`window-bg-${tx}`}
          points={pts(wx, wx2, wx3, wx4)}
          fill="#0D1F3A"
        />
      );
      // Sky gradient
      const wxInner  = iso(tx + 0.15, 0, 0.95);
      const wxInner2 = iso(tx + 0.85, 0, 0.95);
      const wxInner3 = iso(tx + 0.85, 0, 2.45);
      const wxInner4 = iso(tx + 0.15, 0, 2.45);
      segments.push(
        <polygon
          key={`window-inner-${tx}`}
          points={pts(wxInner, wxInner2, wxInner3, wxInner4)}
          fill="#1E4080"
          opacity="0.6"
        />
      );
      // Sun highlight at top of window
      const sunTL = iso(tx + 0.15, 0, 2.1);
      const sunTR = iso(tx + 0.85, 0, 2.1);
      const sunBR = iso(tx + 0.85, 0, 2.45);
      const sunBL = iso(tx + 0.15, 0, 2.45);
      segments.push(
        <polygon
          key={`window-sun-${tx}`}
          points={pts(sunTL, sunTR, sunBR, sunBL)}
          fill="#FDE68A"
          opacity="0.15"
        />
      );

      // Window frame border
      segments.push(
        <polygon
          key={`window-frame-${tx}`}
          points={pts(wx, wx2, wx3, wx4)}
          fill="none"
          stroke="#60A5FA"
          strokeWidth="1.8"
          opacity="0.7"
        />
      );

      // Window cross bars
      const wMidX  = iso(tx + 0.5, 0, 0.95);
      const wMidX2 = iso(tx + 0.5, 0, 2.45);
      const wMidL  = iso(tx + 0.15, 0, 1.7);
      const wMidR  = iso(tx + 0.85, 0, 1.7);
      segments.push(
        <line
          key={`wv-${tx}`}
          x1={wMidX.x.toFixed(1)} y1={wMidX.y.toFixed(1)}
          x2={wMidX2.x.toFixed(1)} y2={wMidX2.y.toFixed(1)}
          stroke="#60A5FA" strokeWidth="1.2" opacity="0.5"
        />,
        <line
          key={`wh-${tx}`}
          x1={wMidL.x.toFixed(1)} y1={wMidL.y.toFixed(1)}
          x2={wMidR.x.toFixed(1)} y2={wMidR.y.toFixed(1)}
          stroke="#60A5FA" strokeWidth="1.2" opacity="0.5"
        />
      );

      // Window sill ledge
      const sillTL = iso(tx + 0.08, -0.05, 0.82);
      const sillTR = iso(tx + 0.92, -0.05, 0.82);
      const sillBR = iso(tx + 0.92, 0, 0.82);
      const sillBL = iso(tx + 0.08, 0, 0.82);
      segments.push(
        <polygon
          key={`sill-top-${tx}`}
          points={pts(sillTL, sillTR, sillBR, sillBL)}
          fill="#2A3A55"
        />
      );
    }
  }

  // Left side wall
  for (let ty = 0; ty < 4; ty++) {
    const BL = iso(0, ty, 0);
    const BR = iso(0, ty + 1, 0);
    const TR = iso(0, ty + 1, 3);
    const TL = iso(0, ty, 3);
    segments.push(
      <polygon
        key={`lwall-${ty}`}
        points={pts(BL, BR, TR, TL)}
        fill="#131A28"
        stroke="rgba(0,0,0,0.4)"
        strokeWidth="0.5"
      />
    );
  }

  // AI wall ambient glow overlay
  {
    const wBL = iso(10, 0, 0);
    const wBR = iso(14, 0, 0);
    const wTR = iso(14, 0, 3);
    const wTL = iso(10, 0, 3);
    segments.push(
      <polygon
        key="ai-wall-glow"
        points={pts(wBL, wBR, wTR, wTL)}
        fill="url(#ai-wall-glow)"
      />
    );
  }

  return <>{segments}</>;
}

// ─── Room Labels (floor-level plaques, NOT floating above walls) ──────────────

function RoomLabels() {
  // Labels placed ON the floor near the front of each room
  // Using foreignObject for clean rendering without floating text issues
  const rooms = [
    {
      pos: iso(1.5, 3.4),
      text: "KOTIB XONASI",
      color: "#38BDF8",
      bg: "rgba(14,165,233,0.12)",
      border: "rgba(56,189,248,0.35)",
    },
    {
      pos: iso(6.5, 3.4),
      text: "TERUVCHI XONASI",
      color: "#818CF8",
      bg: "rgba(99,102,241,0.12)",
      border: "rgba(129,140,248,0.35)",
    },
    {
      pos: iso(11.5, 3.4),
      text: "AI TAHLIL XONASI",
      color: "#A78BFA",
      bg: "rgba(139,92,246,0.12)",
      border: "rgba(167,139,250,0.35)",
    },
    {
      pos: iso(16.0, 3.4),
      text: "DEVONXONA",
      color: "#2DD4BF",
      bg: "rgba(13,148,136,0.12)",
      border: "rgba(45,212,191,0.35)",
    },
  ];

  return (
    <>
      {rooms.map((r) => {
        const w = 120;
        const h = 18;
        return (
          <g key={r.text} style={{ pointerEvents: "none" }}>
            <rect
              x={r.pos.x - w / 2} y={r.pos.y - h / 2}
              width={w} height={h} rx={4}
              fill={r.bg}
              stroke={r.border}
              strokeWidth="1"
            />
            <text
              x={r.pos.x} y={r.pos.y + 4}
              textAnchor="middle"
              fontSize="8"
              fill={r.color}
              fontWeight="700"
              letterSpacing="1.5"
            >
              {r.text}
            </text>
          </g>
        );
      })}
    </>
  );
}

// ─── Glass Dividers ───────────────────────────────────────────────────────────

function GlassDividers() {
  const dividers = [4, 9, 14];
  return (
    <>
      {dividers.map((dtx) => {
        const faces: React.ReactNode[] = [];

        for (let ty = 0; ty < 4; ty++) {
          // Front face of the glass divider (visible face)
          const faceBL = iso(dtx, ty + 1, 0);
          const faceBR = iso(dtx + 0.08, ty + 1, 0);
          const faceTR = iso(dtx + 0.08, ty + 1, 2.6);
          const faceTL = iso(dtx, ty + 1, 2.6);

          faces.push(
            <polygon
              key={`glass-face-${dtx}-${ty}`}
              points={pts(faceBL, faceBR, faceTR, faceTL)}
              fill="rgba(99,102,241,0.07)"
              stroke="rgba(99,102,241,0.25)"
              strokeWidth="1"
            />
          );

          // Top face
          const topTL = iso(dtx, ty, 2.6);
          const topTR = iso(dtx + 0.08, ty, 2.6);
          const topBR = iso(dtx + 0.08, ty + 1, 2.6);
          const topBL = iso(dtx, ty + 1, 2.6);
          faces.push(
            <polygon
              key={`glass-top-${dtx}-${ty}`}
              points={pts(topTL, topTR, topBR, topBL)}
              fill="rgba(99,102,241,0.18)"
              stroke="rgba(99,102,241,0.20)"
              strokeWidth="0.5"
            />
          );

          // Horizontal bar every 0.8 tiles
          const barZ = [0.85, 1.7, 2.5];
          barZ.forEach((z, bi) => {
            const bL = iso(dtx, ty + 1, z);
            const bR = iso(dtx + 0.08, ty + 1, z);
            faces.push(
              <line
                key={`glass-bar-${dtx}-${ty}-${bi}`}
                x1={bL.x.toFixed(1)} y1={bL.y.toFixed(1)}
                x2={bR.x.toFixed(1)} y2={bR.y.toFixed(1)}
                stroke="rgba(148,163,184,0.25)"
                strokeWidth="1"
              />
            );
          });
        }

        // Frame cap on top
        const capTL = iso(dtx - 0.04, 0, 2.65);
        const capTR = iso(dtx + 0.12, 0, 2.65);
        const capBR = iso(dtx + 0.12, 4, 2.65);
        const capBL = iso(dtx - 0.04, 4, 2.65);
        faces.push(
          <polygon
            key={`glass-cap-${dtx}`}
            points={pts(capTL, capTR, capBR, capBL)}
            fill="rgba(51,65,85,0.8)"
            stroke="rgba(100,116,139,0.4)"
            strokeWidth="1"
          />
        );

        return <g key={`divider-${dtx}`}>{faces}</g>;
      })}
    </>
  );
}

// ─── Kotib Room Furniture ─────────────────────────────────────────────────────

function KotibFurniture({ isRecording }: { isRecording: boolean }) {
  // Bookshelf against back wall
  const shelfPos = iso(0.05, 0.05);
  void shelfPos;

  return (
    <g>
      {/* Bookshelf against left back wall */}
      <Cuboid tx={0.05} ty={0.05} tw={0.7} td={0.55} th={2.5}
        topColor="#3A2A18" leftColor="#2A1E10" rightColor="#32241A" />
      {/* Shelf boards */}
      {[0.5, 1.0, 1.5, 2.0].map((z, i) => (
        <Cuboid key={i} tx={0.06} ty={0.06} tz={z} tw={0.68} td={0.52} th={0.06}
          topColor="#4A3520" leftColor="#3A2816" rightColor="#3E2C1A" />
      ))}
      {/* Books on shelf – colored spines */}
      {[
        { tz: 0.58, color: "#DC2626", w: 0.1 },
        { tz: 0.58, color: "#16A34A", w: 0.08, offset: 0.1 },
        { tz: 0.58, color: "#2563EB", w: 0.12, offset: 0.18 },
        { tz: 0.58, color: "#9333EA", w: 0.09, offset: 0.30 },
        { tz: 1.08, color: "#EA580C", w: 0.11 },
        { tz: 1.08, color: "#0891B2", w: 0.09, offset: 0.11 },
        { tz: 1.08, color: "#4F46E5", w: 0.13, offset: 0.20 },
        { tz: 1.58, color: "#B45309", w: 0.10 },
        { tz: 1.58, color: "#047857", w: 0.08, offset: 0.10 },
        { tz: 1.58, color: "#6D28D9", w: 0.11, offset: 0.18 },
      ].map((b, i) => (
        <Cuboid key={`book-${i}`}
          tx={0.08 + (b.offset ?? 0)} ty={0.08} tz={b.tz}
          tw={b.w} td={0.48} th={0.46}
          topColor={b.color} leftColor={b.color} rightColor={b.color}
          topStroke="rgba(255,255,255,0.1)"
        />
      ))}

      {/* Desk shadow */}
      <Cuboid tx={0.9} ty={0.3} tw={2.0} td={0.9} th={0.06}
        topColor="#0A0A0A" leftColor="#080808" rightColor="#090909" />
      {/* Main desk – walnut dark wood */}
      <Cuboid tx={0.9} ty={0.3} tw={2.0} td={0.9} th={0.55}
        topColor="#3A2A18" leftColor="#2A1E10" rightColor="#32241A"
        topStroke="rgba(180,130,60,0.2)" />
      {/* Desk top surface leather pad */}
      <Cuboid tx={1.0} ty={0.35} tz={0.55} tw={1.4} td={0.7} th={0.03}
        topColor="#1A3050" leftColor="#0F1E35" rightColor="#142545"
        topStroke="rgba(96,165,250,0.15)" />

      {/* Monitor stand */}
      <Cuboid tx={1.5} ty={0.55} tz={0.58} tw={0.1} td={0.1} th={0.28}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />
      {/* Monitor base */}
      <Cuboid tx={1.35} ty={0.52} tz={0.58} tw={0.4} td={0.22} th={0.05}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />
      {/* Monitor screen – dark frame */}
      <Cuboid tx={1.28} ty={0.50} tz={0.83} tw={0.54} td={0.09} th={0.48}
        topColor="#1E293B" leftColor="#0F172A" rightColor="#152030" />
      {/* Screen glow */}
      {(() => {
        const BL = iso(1.28, 0.50, 0.83);
        const BR = iso(1.82, 0.50, 0.83);
        const TR = iso(1.82, 0.50, 1.31);
        const TL = iso(1.28, 0.50, 1.31);
        return (
          <polygon points={pts(BL, BR, TR, TL)} fill="#0EA5E930" filter="url(#screen-glow)" />
        );
      })()}
      {/* Screen content lines */}
      {[0.15, 0.25, 0.35].map((dz, i) => {
        const L = iso(1.32, 0.50, 0.90 + dz);
        const R = iso(1.76, 0.50, 0.90 + dz);
        return (
          <line key={i}
            x1={L.x.toFixed(1)} y1={L.y.toFixed(1)}
            x2={R.x.toFixed(1)} y2={R.y.toFixed(1)}
            stroke="#38BDF820" strokeWidth="1.2"
          />
        );
      })}

      {/* Keyboard */}
      <Cuboid tx={1.25} ty={0.70} tz={0.58} tw={0.55} td={0.32} th={0.04}
        topColor="#1E2D45" leftColor="#111E30" rightColor="#152038" />
      {/* Keyboard keys hinted */}
      <Cuboid tx={1.28} ty={0.73} tz={0.62} tw={0.49} td={0.24} th={0.02}
        topColor="#152038" leftColor="#0F172A" rightColor="#11192C" />

      {/* Paper stack */}
      <Cuboid tx={2.5} ty={0.32} tz={0.58} tw={0.32} td={0.42} th={0.04}
        topColor="#F1F5F9" leftColor="#CBD5E1" rightColor="#94A3B8" />
      <Cuboid tx={2.52} ty={0.30} tz={0.62} tw={0.30} td={0.40} th={0.025}
        topColor="#FAFAFA" leftColor="#E2E8F0" rightColor="#CBD5E1" />
      <Cuboid tx={2.54} ty={0.28} tz={0.645} tw={0.28} td={0.38} th={0.02}
        topColor="#F8FAFC" leftColor="#E8EEF5" rightColor="#D4DCE8" />

      {/* Potted plant on desk corner */}
      <Cuboid tx={2.58} ty={0.80} tz={0.58} tw={0.22} td={0.22} th={0.22}
        topColor="#7C2D12" leftColor="#6B2510" rightColor="#5C1F0D" />
      <Cuboid tx={2.52} ty={0.74} tz={0.80} tw={0.34} td={0.34} th={0.5}
        topColor="#166534" leftColor="#14532D" rightColor="#0F3D21" />
      <Cuboid tx={2.56} ty={0.70} tz={1.15} tw={0.26} td={0.28} th={0.35}
        topColor="#16A34A" leftColor="#15803D" rightColor="#14532D" />

      {/* Coffee mug */}
      <Cuboid tx={1.85} ty={0.78} tz={0.58} tw={0.14} td={0.14} th={0.14}
        topColor="#1E293B" leftColor="#0F172A" rightColor="#152030" />
      <Cuboid tx={1.86} ty={0.79} tz={0.72} tw={0.12} td={0.12} th={0.025}
        topColor="#7E3A2C" leftColor="#5A2820" rightColor="#4A2018" />

      {/* Phone handset */}
      <Cuboid tx={2.6} ty={0.38} tz={0.58} tw={0.22} td={0.34} th={0.06}
        topColor="#1E293B" leftColor="#111E30" rightColor="#152038" />
      <Cuboid tx={2.62} ty={0.40} tz={0.64} tw={0.18} td={0.1} th={0.06}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />
      <Cuboid tx={2.62} ty={0.62} tz={0.64} tw={0.18} td={0.08} th={0.06}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />

      {/* Chair seat */}
      <Cuboid tx={1.15} ty={1.55} tw={0.75} td={0.75} th={0.42}
        topColor="#1C2840" leftColor="#0F172A" rightColor="#152030" />
      {/* Chair back */}
      <Cuboid tx={1.15} ty={1.55} tz={0.42} tw={0.75} td={0.13} th={0.65}
        topColor="#243446" leftColor="#141E2C" rightColor="#182438" />
      {/* Chair armrests */}
      <Cuboid tx={1.12} ty={1.57} tz={0.42} tw={0.08} td={0.62} th={0.1}
        topColor="#1E293B" leftColor="#111E30" rightColor="#152038" />
      <Cuboid tx={1.85} ty={1.57} tz={0.42} tw={0.08} td={0.62} th={0.1}
        topColor="#1E293B" leftColor="#111E30" rightColor="#152038" />

      {/* Mic base plate */}
      <Cuboid tx={2.95} ty={0.60} tw={0.32} td={0.20} th={0.05}
        topColor="#0EA5E9" leftColor="#0284C7" rightColor="#0369A1" />
      {/* Mic pole */}
      <Cuboid tx={3.09} ty={0.67} tw={0.06} td={0.06} th={1.45}
        topColor="#475569" leftColor="#334155" rightColor="#3D4F63" />
      {/* Mic head */}
      <Cuboid tx={3.02} ty={0.61} tz={1.45} tw={0.20} td={0.20} th={0.30}
        topColor="#0EA5E9" leftColor="#0284C7" rightColor="#0369A1"
        topStroke="#38BDF8" />
      {/* Mic LED */}
      {(() => {
        const ledPos = iso(3.12, 0.71, 1.74);
        return (
          <circle
            cx={ledPos.x} cy={ledPos.y} r="3.5"
            fill={isRecording ? "#38BDF8" : "#0EA5E940"}
          />
        );
      })()}
    </g>
  );
}

// ─── Teruvchi Room Furniture ──────────────────────────────────────────────────

function TeruvchiFurniture() {
  return (
    <g>
      {/* Filing cabinet against back wall */}
      <Cuboid tx={5.05} ty={0.05} tw={0.6} td={0.55} th={1.6}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />
      {/* Cabinet drawers */}
      {[0.1, 0.45, 0.80, 1.15].map((z, i) => (
        <g key={i}>
          <Cuboid tx={5.06} ty={0.40} tz={z} tw={0.58} td={0.18} th={0.30}
            topColor="#2D3A4A" leftColor="#1A2535" rightColor="#222F3E" />
          {/* Drawer handle */}
          {(() => {
            const hPos = iso(5.35, 0.57, z + 0.15);
            return <circle cx={hPos.x} cy={hPos.y} r="3" fill="#94A3B8" />;
          })()}
        </g>
      ))}

      {/* Desk – dark walnut */}
      <Cuboid tx={5.5} ty={0.28} tw={2.4} td={0.95} th={0.55}
        topColor="#3A2A18" leftColor="#2A1E10" rightColor="#32241A"
        topStroke="rgba(148,130,100,0.2)" />
      {/* Leather desk pad */}
      <Cuboid tx={5.6} ty={0.33} tz={0.55} tw={1.6} td={0.75} th={0.03}
        topColor="#1A1A3A" leftColor="#10102A" rightColor="#151535"
        topStroke="rgba(99,102,241,0.18)" />

      {/* Monitor 1 stand */}
      <Cuboid tx={5.85} ty={0.52} tz={0.58} tw={0.1} td={0.1} th={0.28}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />
      <Cuboid tx={5.70} ty={0.49} tz={0.58} tw={0.40} td={0.20} th={0.05}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />
      {/* Monitor 1 screen */}
      <Cuboid tx={5.64} ty={0.47} tz={0.83} tw={0.52} td={0.09} th={0.50}
        topColor="#1E293B" leftColor="#0F172A" rightColor="#152030" />
      {(() => {
        const BL = iso(5.64, 0.47, 0.83);
        const BR = iso(6.16, 0.47, 0.83);
        const TR = iso(6.16, 0.47, 1.33);
        const TL = iso(5.64, 0.47, 1.33);
        return <polygon points={pts(BL, BR, TR, TL)} fill="#6366F128" filter="url(#screen-glow)" />;
      })()}

      {/* Monitor 2 stand */}
      <Cuboid tx={6.72} ty={0.50} tz={0.58} tw={0.1} td={0.1} th={0.28}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />
      <Cuboid tx={6.57} ty={0.47} tz={0.58} tw={0.40} td={0.20} th={0.05}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />
      {/* Monitor 2 screen */}
      <Cuboid tx={6.50} ty={0.45} tz={0.83} tw={0.52} td={0.09} th={0.50}
        topColor="#1E293B" leftColor="#0F172A" rightColor="#152030" />
      {(() => {
        const BL = iso(6.50, 0.45, 0.83);
        const BR = iso(7.02, 0.45, 0.83);
        const TR = iso(7.02, 0.45, 1.33);
        const TL = iso(6.50, 0.45, 1.33);
        return <polygon points={pts(BL, BR, TR, TL)} fill="#818CF828" filter="url(#screen-glow)" />;
      })()}

      {/* Wide keyboard */}
      <Cuboid tx={5.85} ty={0.72} tz={0.58} tw={0.95} td={0.32} th={0.04}
        topColor="#1E2D45" leftColor="#111E30" rightColor="#152038" />

      {/* Document tray */}
      <Cuboid tx={7.45} ty={0.30} tz={0.58} tw={0.55} td={0.58} th={0.18}
        topColor="#374151" leftColor="#1F2937" rightColor="#252D3A" />
      {/* Stacked papers */}
      <Cuboid tx={7.50} ty={0.33} tz={0.76} tw={0.45} td={0.48} th={0.06}
        topColor="#FAFAFA" leftColor="#E2E8F0" rightColor="#CBD5E1" />
      <Cuboid tx={7.52} ty={0.31} tz={0.82} tw={0.40} td={0.44} th={0.04}
        topColor="#FEF9C3" leftColor="#FEF08A" rightColor="#FDE047" />

      {/* Coffee thermos */}
      <Cuboid tx={7.50} ty={0.88} tz={0.58} tw={0.14} td={0.14} th={0.28}
        topColor="#1E293B" leftColor="#0F172A" rightColor="#152030" />
      {/* Thermos cap */}
      <Cuboid tx={7.49} ty={0.87} tz={0.86} tw={0.16} td={0.16} th={0.06}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />

      {/* Chair seat */}
      <Cuboid tx={6.20} ty={1.62} tw={0.75} td={0.75} th={0.42}
        topColor="#1C1C3A" leftColor="#0F0F25" rightColor="#151530" />
      {/* Chair back */}
      <Cuboid tx={6.20} ty={1.62} tz={0.42} tw={0.75} td={0.13} th={0.65}
        topColor="#243446" leftColor="#141E2C" rightColor="#182438" />
      {/* Armrests */}
      <Cuboid tx={6.17} ty={1.64} tz={0.42} tw={0.08} td={0.62} th={0.1}
        topColor="#1E293B" leftColor="#111E30" rightColor="#152038" />
      <Cuboid tx={6.90} ty={1.64} tz={0.42} tw={0.08} td={0.62} th={0.1}
        topColor="#1E293B" leftColor="#111E30" rightColor="#152038" />

      {/* Potted plant near divider */}
      <Cuboid tx={8.70} ty={3.40} tw={0.36} td={0.36} th={0.38}
        topColor="#7C2D12" leftColor="#6B2510" rightColor="#5C1F0D" />
      <Cuboid tx={8.60} ty={3.30} tz={0.38} tw={0.56} td={0.56} th={0.6}
        topColor="#15803D" leftColor="#14532D" rightColor="#0F3D21" />
      <Cuboid tx={8.66} ty={3.22} tz={0.85} tw={0.44} td={0.48} th={0.45}
        topColor="#16A34A" leftColor="#14532D" rightColor="#104232" />
    </g>
  );
}

// ─── AI Room Furniture ────────────────────────────────────────────────────────

function AIFurniture({ isSummarizing, reduced }: { isSummarizing: boolean; reduced: boolean }) {
  const ledColors = ["#10B981", "#0EA5E9", "#6366F1", "#10B981", "#F59E0B", "#0EA5E9", "#10B981", "#6366F1", "#0EA5E9", "#10B981"];

  return (
    <g>
      {/* Ambient blue glow light strips on back wall */}
      {[0.4, 0.9, 1.4, 1.9].map((z, i) => {
        const stripL = iso(10.05, 0, z);
        const stripR = iso(13.95, 0, z);
        return (
          <line key={i}
            x1={stripL.x.toFixed(1)} y1={stripL.y.toFixed(1)}
            x2={stripR.x.toFixed(1)} y2={stripR.y.toFixed(1)}
            stroke="#7C3AED"
            strokeWidth="1.5"
            opacity={isSummarizing ? "0.6" : "0.2"}
          />
        );
      })}

      {/* Server rack 1 */}
      <Cuboid tx={10.15} ty={0.12} tw={0.95} td={0.85} th={2.4}
        topColor="#1E1040" leftColor="#120B28" rightColor="#160D30" />
      {/* Rack door frame */}
      <Cuboid tx={10.15} ty={0.94} tz={0.0} tw={0.95} td={0.05} th={2.4}
        topColor="#2D1F5E" leftColor="#7C3AED30" rightColor="#4C1D9540" />

      {/* Rack slots with LEDs */}
      {[...Array(10)].map((_, i) => (
        <g key={`slot-${i}`}>
          <Cuboid
            tx={10.22} ty={0.65} tz={0.1 + i * 0.22} tw={0.80} td={0.05} th={0.18}
            topColor="#1A1040" leftColor="#0F0828" rightColor="#130C32"
          />
          {isSummarizing && !reduced ? (
            <motion.g>
              {(() => {
                const ledPos = iso(10.28, 1.07, 0.16 + i * 0.22 + 0.09);
                return (
                  <motion.circle
                    cx={ledPos.x} cy={ledPos.y} r="2.5"
                    fill={ledColors[i % ledColors.length]}
                    animate={{ opacity: [0.3, 1, 0.3] }}
                    transition={{ duration: 0.7, repeat: Infinity, delay: i * 0.09 }}
                  />
                );
              })()}
            </motion.g>
          ) : (
            (() => {
              const ledPos = iso(10.28, 1.07, 0.16 + i * 0.22 + 0.09);
              return (
                <circle cx={ledPos.x} cy={ledPos.y} r="2.5"
                  fill={ledColors[i % ledColors.length]} opacity="0.25" />
              );
            })()
          )}
        </g>
      ))}

      {/* Server rack 2 (smaller) */}
      <Cuboid tx={10.15} ty={3.05} tw={0.95} td={0.75} th={1.8}
        topColor="#1E1040" leftColor="#120B28" rightColor="#160D30" />
      {[...Array(7)].map((_, i) => {
        const ledPos = iso(10.22, 3.72, 0.08 + i * 0.24 + 0.08);
        return (
          <g key={`rack2-${i}`}>
            <Cuboid tx={10.22} ty={3.55} tz={0.08 + i * 0.24} tw={0.80} td={0.05} th={0.18}
              topColor="#1A1040" leftColor="#0F0828" rightColor="#130C32" />
            <circle cx={ledPos.x} cy={ledPos.y} r="2"
              fill={ledColors[(i + 3) % ledColors.length]}
              opacity={isSummarizing ? "0.8" : "0.2"} />
          </g>
        );
      })}

      {/* AI desk – dark with purple accent */}
      <Cuboid tx={11.1} ty={0.25} tw={1.6} td={0.95} th={0.55}
        topColor="#1E1040" leftColor="#15103C" rightColor="#1A1345"
        topStroke="rgba(167,139,250,0.20)" />
      {/* Desk leather pad */}
      <Cuboid tx={11.2} ty={0.30} tz={0.55} tw={1.2} td={0.75} th={0.03}
        topColor="#160E38" leftColor="#100A28" rightColor="#140C30"
        topStroke="rgba(139,92,246,0.22)" />

      {/* Monitor stand */}
      <Cuboid tx={11.65} ty={0.52} tz={0.58} tw={0.1} td={0.1} th={0.32}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />
      <Cuboid tx={11.50} ty={0.49} tz={0.58} tw={0.40} td={0.20} th={0.05}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />
      {/* Widescreen monitor */}
      <Cuboid tx={11.28} ty={0.44} tz={0.88} tw={0.84} td={0.09} th={0.58}
        topColor="#1E293B" leftColor="#0F172A" rightColor="#152030" />
      {/* Screen glow – purple AI */}
      {(() => {
        const BL = iso(11.28, 0.44, 0.88);
        const BR = iso(12.12, 0.44, 0.88);
        const TR = iso(12.12, 0.44, 1.46);
        const TL = iso(11.28, 0.44, 1.46);
        return <polygon points={pts(BL, BR, TR, TL)} fill="#8B5CF630" filter="url(#screen-glow)" />;
      })()}
      {/* AI screen content lines */}
      {[0.12, 0.24, 0.36, 0.46].map((dz, i) => {
        const L = iso(11.32, 0.44, 0.92 + dz);
        const R = iso(12.08, 0.44, 0.92 + dz);
        const lineW = i === 1 ? "0.6" : "1.2";
        return (
          <line key={i}
            x1={L.x.toFixed(1)} y1={L.y.toFixed(1)}
            x2={R.x.toFixed(1)} y2={R.y.toFixed(1)}
            stroke="#A78BFA25" strokeWidth={lineW}
          />
        );
      })}

      {/* AI chair */}
      <Cuboid tx={11.55} ty={1.55} tw={0.75} td={0.75} th={0.42}
        topColor="#1A1040" leftColor="#0F0828" rightColor="#130C32" />
      <Cuboid tx={11.55} ty={1.55} tz={0.42} tw={0.75} td={0.13} th={0.68}
        topColor="#2D1F5E" leftColor="#1E1040" rightColor="#231548" />
      <Cuboid tx={11.52} ty={1.57} tz={0.42} tw={0.08} td={0.62} th={0.1}
        topColor="#1E293B" leftColor="#111E30" rightColor="#152038" />
      <Cuboid tx={12.25} ty={1.57} tz={0.42} tw={0.08} td={0.62} th={0.1}
        topColor="#1E293B" leftColor="#111E30" rightColor="#152038" />

      {/* Large potted plant corner */}
      <Cuboid tx={13.40} ty={3.35} tw={0.45} td={0.45} th={0.48}
        topColor="#7C2D12" leftColor="#6B2510" rightColor="#5C1F0D" />
      <Cuboid tx={13.28} ty={3.22} tz={0.48} tw={0.68} td={0.68} th={0.75}
        topColor="#166534" leftColor="#14532D" rightColor="#0F3D21" />
      <Cuboid tx={13.36} ty={3.10} tz={1.10} tw={0.52} td={0.56} th={0.58}
        topColor="#15803D" leftColor="#14532D" rightColor="#104232" />
      <Cuboid tx={13.42} ty={3.04} tz={1.55} tw={0.40} td={0.44} th={0.38}
        topColor="#16A34A" leftColor="#15803D" rightColor="#14532D" />
    </g>
  );
}

// ─── Devonxona Furniture ──────────────────────────────────────────────────────

function DevonxonaFurniture() {
  return (
    <g>
      {/* Teal ambient light strips on right wall */}
      {[0.4, 0.9, 1.4].map((z, i) => {
        const stripL = iso(14.05, 0, z);
        const stripR = iso(17.95, 0, z);
        return (
          <line key={i}
            x1={stripL.x.toFixed(1)} y1={stripL.y.toFixed(1)}
            x2={stripR.x.toFixed(1)} y2={stripR.y.toFixed(1)}
            stroke="#0D9488"
            strokeWidth="1.5"
            opacity="0.25"
          />
        );
      })}

      {/* Large L-shaped desk — main body */}
      <Cuboid tx={14.2} ty={0.3} tw={2.5} td={0.9} th={0.55}
        topColor="#2D1B0E" leftColor="#1E1209" rightColor="#261509"
        topStroke="rgba(45,212,191,0.15)" />
      {/* L-shaped wing (extends along ty) */}
      <Cuboid tx={14.2} ty={1.2} tw={0.9} td={1.0} th={0.55}
        topColor="#2D1B0E" leftColor="#1E1209" rightColor="#261509"
        topStroke="rgba(45,212,191,0.10)" />
      {/* Desk surface leather pad */}
      <Cuboid tx={14.3} ty={0.35} tz={0.55} tw={2.3} td={0.75} th={0.03}
        topColor="#0E1A1A" leftColor="#081414" rightColor="#0A1818"
        topStroke="rgba(45,212,191,0.18)" />

      {/* Document tray tower — 3 levels */}
      <Cuboid tx={14.35} ty={0.38} tz={0.58} tw={0.5} td={0.3} th={0.08}
        topColor="#374151" leftColor="#1F2937" rightColor="#252D3A" />
      <Cuboid tx={14.35} ty={0.38} tz={0.66} tw={0.5} td={0.3} th={0.08}
        topColor="#374151" leftColor="#1F2937" rightColor="#252D3A" />
      <Cuboid tx={14.35} ty={0.38} tz={0.74} tw={0.5} td={0.3} th={0.08}
        topColor="#374151" leftColor="#1F2937" rightColor="#252D3A" />
      {/* Papers in trays */}
      <Cuboid tx={14.37} ty={0.40} tz={0.68} tw={0.46} td={0.26} th={0.04}
        topColor="#FAFAFA" leftColor="#E2E8F0" rightColor="#CBD5E1" />
      <Cuboid tx={14.37} ty={0.40} tz={0.76} tw={0.46} td={0.26} th={0.04}
        topColor="#FEF9C3" leftColor="#FEF08A" rightColor="#FDE047" />
      <Cuboid tx={14.37} ty={0.40} tz={0.84} tw={0.46} td={0.26} th={0.04}
        topColor="#F8FAFC" leftColor="#E2E8F0" rightColor="#D4DCE8" />

      {/* Large monitor */}
      <Cuboid tx={15.5} ty={0.48} tz={0.58} tw={0.1} td={0.1} th={0.30}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />
      <Cuboid tx={15.35} ty={0.45} tz={0.58} tw={0.40} td={0.20} th={0.05}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245" />
      <Cuboid tx={15.28} ty={0.43} tz={0.83} tw={0.65} td={0.09} th={0.55}
        topColor="#1E293B" leftColor="#0F172A" rightColor="#152030" />
      {/* Screen glow — teal */}
      {(() => {
        const BL = iso(15.28, 0.43, 0.83);
        const BR = iso(15.93, 0.43, 0.83);
        const TR = iso(15.93, 0.43, 1.38);
        const TL = iso(15.28, 0.43, 1.38);
        return <polygon points={pts(BL, BR, TR, TL)} fill="#0D948830" filter="url(#screen-glow)" />;
      })()}

      {/* Stamp/seal — circular top view on desk surface */}
      {(() => {
        const stampPos = iso(16.4, 0.55, 0.58);
        return (
          <>
            <ellipse cx={stampPos.x} cy={stampPos.y} rx="10" ry="5"
              fill="#7C2D12" stroke="#92400E" strokeWidth="1" />
            <ellipse cx={stampPos.x} cy={stampPos.y} rx="6" ry="3"
              fill="#B45309" opacity="0.8" />
          </>
        );
      })()}

      {/* Stack of papers on desk */}
      <Cuboid tx={16.0} ty={0.32} tz={0.58} tw={0.32} td={0.42} th={0.04}
        topColor="#F1F5F9" leftColor="#CBD5E1" rightColor="#94A3B8" />
      <Cuboid tx={16.02} ty={0.30} tz={0.62} tw={0.30} td={0.40} th={0.025}
        topColor="#FAFAFA" leftColor="#E2E8F0" rightColor="#CBD5E1" />
      <Cuboid tx={16.04} ty={0.28} tz={0.645} tw={0.28} td={0.38} th={0.02}
        topColor="#F8FAFC" leftColor="#E8EEF5" rightColor="#D4DCE8" />

      {/* Keyboard */}
      <Cuboid tx={15.55} ty={0.68} tz={0.58} tw={0.55} td={0.30} th={0.04}
        topColor="#1E2D45" leftColor="#111E30" rightColor="#152038" />

      {/* L-shape desk extension */}
      <Cuboid tx={16.5} ty={0.3} tw={1.8} td={0.9} th={0.55}
        topColor="#2D1B0E" leftColor="#1E1209" rightColor="#261509"
        topStroke="rgba(45,212,191,0.12)" />

      {/* Meeting table (dark green top) */}
      <Cuboid tx={15.0} ty={2.0} tw={2.5} td={1.5} th={0.45}
        topColor="#064E3B" leftColor="#022C22" rightColor="#043D2F"
        topStroke="rgba(45,212,191,0.20)" />
      {/* Meeting table surface */}
      <Cuboid tx={15.05} ty={2.05} tz={0.45} tw={2.4} td={1.4} th={0.03}
        topColor="#065F46" leftColor="#034636" rightColor="#044D3C"
        topStroke="rgba(52,211,153,0.15)" />

      {/* Meeting chairs */}
      <Cuboid tx={15.2} ty={3.55} tw={0.65} td={0.65} th={0.38}
        topColor="#0D1E0D" leftColor="#080F08" rightColor="#0C160C" />
      <Cuboid tx={15.2} ty={3.55} tz={0.38} tw={0.65} td={0.12} th={0.50}
        topColor="#112011" leftColor="#0A180A" rightColor="#0D1C0D" />
      <Cuboid tx={16.1} ty={3.55} tw={0.65} td={0.65} th={0.38}
        topColor="#0D1E0D" leftColor="#080F08" rightColor="#0C160C" />
      <Cuboid tx={16.1} ty={3.55} tz={0.38} tw={0.65} td={0.12} th={0.50}
        topColor="#112011" leftColor="#0A180A" rightColor="#0D1C0D" />
      <Cuboid tx={17.0} ty={3.55} tw={0.65} td={0.65} th={0.38}
        topColor="#0D1E0D" leftColor="#080F08" rightColor="#0C160C" />
      <Cuboid tx={17.0} ty={3.55} tz={0.38} tw={0.65} td={0.12} th={0.50}
        topColor="#112011" leftColor="#0A180A" rightColor="#0D1C0D" />

      {/* Chair — dark green leather */}
      <Cuboid tx={15.3} ty={1.55} tw={0.75} td={0.75} th={0.42}
        topColor="#064E3B" leftColor="#022C22" rightColor="#043D2F" />
      <Cuboid tx={15.3} ty={1.55} tz={0.42} tw={0.75} td={0.13} th={0.65}
        topColor="#065F46" leftColor="#034636" rightColor="#044D3C" />
      <Cuboid tx={15.27} ty={1.57} tz={0.42} tw={0.08} td={0.62} th={0.1}
        topColor="#0F172A" leftColor="#0A1020" rightColor="#0C1428" />
      <Cuboid tx={16.00} ty={1.57} tz={0.42} tw={0.08} td={0.62} th={0.1}
        topColor="#0F172A" leftColor="#0A1020" rightColor="#0C1428" />

      {/* Filing cabinet against back wall */}
      <Cuboid tx={17.05} ty={0.08} tw={0.70} td={0.60} th={1.8}
        topColor="#1A2535" leftColor="#0F1929" rightColor="#111E30" />
      {[0.1, 0.5, 0.9, 1.3].map((z, i) => (
        <Cuboid key={`devcab-${i}`} tx={17.06} ty={0.45} tz={z} tw={0.68} td={0.22} th={0.32}
          topColor="#1E2D45" leftColor="#111E30" rightColor="#152038" />
      ))}

      {/* Plant in corner */}
      <Cuboid tx={17.45} ty={3.30} tw={0.38} td={0.38} th={0.40}
        topColor="#7C2D12" leftColor="#6B2510" rightColor="#5C1F0D" />
      <Cuboid tx={17.35} ty={3.20} tz={0.40} tw={0.58} td={0.58} th={0.65}
        topColor="#0F766E" leftColor="#0D5E58" rightColor="#0A4D47" />
      <Cuboid tx={17.41} ty={3.12} tz={0.92} tw={0.44} td={0.48} th={0.40}
        topColor="#14B8A6" leftColor="#0D9488" rightColor="#0A7A71" />
    </g>
  );
}

// ─── Corridor Objects ─────────────────────────────────────────────────────────

function CorridorObjects() {
  return (
    <g>
      {/* Potted plant — between kotib and teruvchi rooms */}
      <Cuboid tx={4.4} ty={3.6} tw={0.3} td={0.3} th={0.4}
        topColor="#1A3320" leftColor="#0F2015" rightColor="#142818"
        topStroke="rgba(34,197,94,0.3)" />
      {/* Plant top (leaves) */}
      {[0,1,2].map(i => {
        const lp = iso(4.55, 3.75, 0.7 + i*0.1);
        return <ellipse key={i} cx={lp.x + (i-1)*6} cy={lp.y} rx={10} ry={5}
          fill="#166534" opacity={0.8-i*0.15} />;
      })}

      {/* Water cooler — in corridor */}
      <Cuboid tx={9.4} ty={3.6} tw={0.28} td={0.28} th={0.7}
        topColor="#1E3A5F" leftColor="#122438" rightColor="#1A2E4A"
        topStroke="rgba(96,165,250,0.4)" />
      {/* Water bottle top */}
      {(() => {
        const wp = iso(9.54, 3.74, 0.9);
        return <ellipse cx={wp.x} cy={wp.y} rx={8} ry={4} fill="#3B82F6" opacity="0.7" />;
      })()}

      {/* Potted plant — between teruvchi and AI */}
      <Cuboid tx={9.4} ty={3.3} tw={0.3} td={0.3} th={0.4}
        topColor="#1A3320" leftColor="#0F2015" rightColor="#142818"
        topStroke="rgba(34,197,94,0.3)" />
      {[0,1,2].map(i => {
        const lp = iso(9.55, 3.45, 0.7 + i*0.1);
        return <ellipse key={i} cx={lp.x + (i-1)*6} cy={lp.y} rx={10} ry={5}
          fill="#15803D" opacity={0.8-i*0.15} />;
      })}

      {/* Notice board on divider between rooms */}
      <Cuboid tx={4.05} ty={1.5} tw={0.07} td={0.7} th={0.8}
        topColor="#92400E" leftColor="#78350F" rightColor="#7C2D12"
        topStroke="rgba(251,191,36,0.4)" />

      {/* Printer/copier in corridor near AI room */}
      <Cuboid tx={13.2} ty={3.5} tw={0.7} td={0.55} th={0.45}
        topColor="#1E293B" leftColor="#0F172A" rightColor="#152030"
        topStroke="rgba(148,163,184,0.3)" />
      <Cuboid tx={13.25} ty={3.52} tz={0.45} tw={0.6} td={0.5} th={0.08}
        topColor="#334155" leftColor="#1E293B" rightColor="#263245"
        topStroke="rgba(148,163,184,0.2)" />

      {/* Reception/info desk in corridor center */}
      <Cuboid tx={6.0} ty={3.8} tw={1.6} td={0.6} th={0.55}
        topColor="#2D1B0E" leftColor="#1E1209" rightColor="#261509"
        topStroke="rgba(180,130,60,0.25)" />
      <Cuboid tx={6.05} ty={3.82} tz={0.55} tw={1.5} td={0.55} th={0.04}
        topColor="#1A0F06" leftColor="#120A04" rightColor="#160C05"
        topStroke="rgba(180,130,60,0.15)" />
    </g>
  );
}

// ─── Deputy Desks ─────────────────────────────────────────────────────────────

interface DeputyDesksProps {
  deputies: Deputy[];
  stage: OfficeStage;
  reduced: boolean;
}

function DeputyDesks({ deputies, stage, reduced }: DeputyDesksProps) {
  const displayDeputies = deputies.slice(0, 6);
  const showPlaceholders = deputies.length === 0;
  const count = showPlaceholders ? 3 : displayDeputies.length;
  const totalTiles = 14;
  const deskSpacing = totalTiles / Math.max(count, 1);
  const isDone = stage === "done";

  const items = showPlaceholders
    ? [null, null, null]
    : displayDeputies;

  return (
    <>
      {/* Deputies zone floor mosaic / seal */}
      {(() => {
        const sealPos = iso(6.5, 7.2);
        return (
          <g style={{ pointerEvents: "none" }}>
            {/* Outer ring */}
            <ellipse cx={sealPos.x} cy={sealPos.y} rx={85} ry={38}
              fill="none" stroke="rgba(16,185,129,0.18)" strokeWidth="2" />
            {/* Inner ring */}
            <ellipse cx={sealPos.x} cy={sealPos.y} rx={62} ry={28}
              fill="none" stroke="rgba(16,185,129,0.12)" strokeWidth="1.5" />
            {/* Decorative dashes */}
            {[...Array(12)].map((_, i) => {
              const angle = (i / 12) * Math.PI * 2;
              const ex = sealPos.x + Math.cos(angle) * 72;
              const ey = sealPos.y + Math.sin(angle) * 32;
              return (
                <circle key={i} cx={ex} cy={ey} r="2"
                  fill="rgba(16,185,129,0.25)" />
              );
            })}
            <text
              x={sealPos.x} y={sealPos.y + 4}
              textAnchor="middle" fontSize="7" fill="rgba(52,211,153,0.35)"
              fontWeight="700" letterSpacing="2"
            >
              O&apos;RINBOSARLAR
            </text>
          </g>
        );
      })()}

      {items.map((dep, i) => {
        const dtx = i * deskSpacing + 0.4;
        const dty = 5.2;

        // PRIMARY: position/department name
        const primaryText = dep
          ? dep.position.length > 22
            ? dep.position.slice(0, 22) + "…"
            : dep.position
          : "Bo'lim";

        // SECONDARY: personal name
        const secondaryText = dep
          ? dep.full_name.length > 18
            ? dep.full_name.slice(0, 18) + "…"
            : dep.full_name
          : "Yuklanmoqda...";

        // Floating pill position — above the desk surface
        const pillPos = iso(dtx + 0.9, dty + 0.25, 1.6);

        return (
          <g key={dep ? dep.id : `placeholder-${i}`} opacity={dep ? 1 : 0.45}>
            {/* Desk – dark walnut with green accent */}
            <Cuboid tx={dtx} ty={dty} tw={1.8} td={0.95} th={0.52}
              topColor="#1A2E1A" leftColor="#0F1C0F" rightColor="#122015"
              topStroke="rgba(16,185,129,0.18)" />
            {/* Desk top leather */}
            <Cuboid tx={dtx + 0.08} ty={dty + 0.06} tz={0.52} tw={1.64} td={0.78} th={0.03}
              topColor="#0D1E10" leftColor="#081509" rightColor="#0A1A0C"
              topStroke="rgba(52,211,153,0.12)" />

            {/* Monitor */}
            <Cuboid tx={dtx + 0.5} ty={dty + 0.28} tz={0.55} tw={0.52} td={0.09} th={0.44}
              topColor="#1E293B" leftColor="#0F172A" rightColor="#152030" />
            {/* Screen glow */}
            {(() => {
              const BL = iso(dtx + 0.5, dty + 0.28, 0.55);
              const BR = iso(dtx + 1.02, dty + 0.28, 0.55);
              const TR = iso(dtx + 1.02, dty + 0.28, 0.99);
              const TL = iso(dtx + 0.5, dty + 0.28, 0.99);
              return <polygon points={pts(BL, BR, TR, TL)} fill="#10B98120" />;
            })()}

            {/* Keyboard */}
            <Cuboid tx={dtx + 0.35} ty={dty + 0.55} tz={0.55} tw={0.65} td={0.25} th={0.04}
              topColor="#1A2535" leftColor="#0F1929" rightColor="#111E30" />

            {/* Nameplate on front edge — aesthetic only */}
            <Cuboid tx={dtx + 0.08} ty={dty + 0.90} tz={0.0} tw={1.64} td={0.07} th={0.30}
              topColor="#064E3B" leftColor="#10B98125" rightColor="#10B98118"
              topStroke="#10B981" />

            {/* Floating label pill above desk — clearly visible from isometric view */}
            <rect
              x={pillPos.x - 52} y={pillPos.y - 10}
              width={104} height={20} rx={10}
              fill="rgba(2,20,8,0.95)" stroke="#10B981" strokeWidth="1.5"
              style={{ pointerEvents: "none" }}
            />
            <text
              x={pillPos.x} y={pillPos.y + 4}
              textAnchor="middle" fontSize="9.5" fill="#6EE7B7" fontWeight="800"
              letterSpacing="0.3"
              style={{ pointerEvents: "none" }}
            >
              {primaryText}
            </text>
            <text
              x={pillPos.x} y={pillPos.y + 14}
              textAnchor="middle" fontSize="7.5" fill="#34D399" opacity="0.75"
              style={{ pointerEvents: "none" }}
            >
              {secondaryText}
            </text>
            {/* Stem line from pill to desk */}
            {(() => {
              const deskTop = iso(dtx + 0.9, dty + 0.25, 0.56);
              return (
                <line
                  x1={pillPos.x} y1={pillPos.y + 10}
                  x2={deskTop.x} y2={deskTop.y}
                  stroke="#10B981" strokeWidth="0.8" strokeOpacity="0.35"
                  style={{ pointerEvents: "none" }}
                />
              );
            })()}

            {/* Small filing cabinet at back of each deputy desk */}
            <Cuboid
              tx={dtx + 0.05} ty={dty + 0.05} tw={0.45} td={0.35} th={0.80}
              topColor="#1A2E1A" leftColor="#0F1C0F" rightColor="#122015"
              topStroke="rgba(16,185,129,0.2)"
            />

            {/* Partition between desks — thin tall divider */}
            {i < items.length - 1 && (
              <Cuboid
                tx={dtx + 1.85} ty={dty - 0.05} tw={0.08} td={1.0} th={0.85}
                topColor="#0F1F0F" leftColor="#0A150A" rightColor="#0D1A0D"
                topStroke="rgba(16,185,129,0.25)"
              />
            )}

            {/* Chair */}
            <Cuboid tx={dtx + 0.52} ty={dty + 1.22} tw={0.72} td={0.68} th={0.38}
              topColor="#0D1E0D" leftColor="#080F08" rightColor="#0C160C" />
            <Cuboid tx={dtx + 0.52} ty={dty + 1.22} tz={0.38} tw={0.72} td={0.12} th={0.55}
              topColor="#112011" leftColor="#0A180A" rightColor="#0D1C0D" />

            {/* Document on desk when done */}
            {isDone && dep && !reduced && (
              <motion.g
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                transition={{ delay: i * 0.3, duration: 0.5 }}
              >
                {[0, 1, 2].map((j) => {
                  const paperFill = j === 0 ? "#FEF9C3" : j === 1 ? "#FEF08A" : "#F8FAFC";
                  return (
                    <Cuboid
                      key={j}
                      tx={dtx + 1.1} ty={dty + 0.35} tz={0.55 + j * 0.025}
                      tw={0.5} td={0.35} th={0.025}
                      topColor={paperFill}
                      leftColor="#CBD5E1"
                      rightColor="#94A3B8"
                    />
                  );
                })}
              </motion.g>
            )}
          </g>
        );
      })}
    </>
  );
}

// ─── Character ────────────────────────────────────────────────────────────────

interface IsoCharacterProps {
  suit: string;
  skin?: string;
  hair?: string;
  legs: string;
  label: string;
  labelColor: string;
  isWorking?: boolean;
  reduced?: boolean;
  glasses?: boolean;
  beard?: boolean;
  hairStyle?: "short" | "long" | "bun";
}

function IsoCharacter({
  suit, skin = "#F5CBA7", hair = "#2C1810", legs,
  label, labelColor, isWorking = false, reduced = false,
  glasses = false, beard = false, hairStyle = "short",
}: IsoCharacterProps) {
  return (
    <g>
      {/* Shadow on floor */}
      <ellipse cx="0" cy="18" rx="16" ry="6" fill="rgba(0,0,0,0.4)" />
      {/* Shoes */}
      <ellipse cx="-5" cy="12" rx="6" ry="3" fill="#1C1C1C" />
      <ellipse cx="5" cy="14" rx="6" ry="3" fill="#1C1C1C" />
      {/* Legs */}
      <rect x="-8" y="2" width="7" height="12" rx="3" fill={legs} />
      <rect x="1" y="4" width="7" height="12" rx="3" fill={legs} />
      {/* Torso */}
      <rect x="-11" y="-14" width="22" height="20" rx="5" fill={suit} />
      {/* Lapels */}
      <polygon points="-4,-14 0,-6 4,-14" fill="white" opacity="0.15" />
      {/* Shirt/tie */}
      <rect x="-2" y="-12" width="4" height="14" rx="1" fill="white" opacity="0.2" />
      {/* Shoulder highlight */}
      <rect x="-11" y="-14" width="22" height="5" rx="4" fill="white" opacity="0.08" />
      {/* Neck */}
      <rect x="-5" y="-20" width="10" height="8" rx="3" fill={skin} />
      {/* Head */}
      <ellipse cx="0" cy="-32" rx="14" ry="15" fill={skin} />
      {/* Hair by style */}
      {hairStyle === "short" && (
        <path d="M -12 -38 Q -14 -52 0 -56 Q 14 -52 12 -38 Q 6 -44 0 -46 Q -6 -44 -12 -38 Z" fill={hair} />
      )}
      {hairStyle === "long" && (
        <>
          <path d="M -12 -38 Q -14 -52 0 -56 Q 14 -52 12 -38 Q 6 -44 0 -46 Q -6 -44 -12 -38 Z" fill={hair} />
          {/* Long hair flowing down sides */}
          <path d="M -12 -38 Q -18 -20 -14 -2" stroke={hair} strokeWidth="5" fill="none" strokeLinecap="round" />
          <path d="M 12 -38 Q 18 -20 14 -2" stroke={hair} strokeWidth="5" fill="none" strokeLinecap="round" />
        </>
      )}
      {hairStyle === "bun" && (
        <>
          <path d="M -12 -38 Q -14 -52 0 -56 Q 14 -52 12 -38 Q 6 -44 0 -46 Q -6 -44 -12 -38 Z" fill={hair} />
          {/* Bun circle at back top */}
          <circle cx="0" cy="-54" r="7" fill={hair} />
          <circle cx="0" cy="-54" r="4" fill={hair} opacity="0.7" />
        </>
      )}
      {/* Ears */}
      <ellipse cx="-14" cy="-32" rx="3" ry="5" fill={skin} />
      <ellipse cx="14" cy="-32" rx="3" ry="5" fill={skin} />
      {/* Eyes */}
      <ellipse cx="-5" cy="-34" rx="3" ry="3.5" fill="white" />
      <ellipse cx="5" cy="-34" rx="3" ry="3.5" fill="white" />
      <circle cx="-5" cy="-34" r="2" fill="#1C1C1C" />
      <circle cx="5" cy="-34" r="2" fill="#1C1C1C" />
      <circle cx="-4" cy="-35" r="0.8" fill="white" />
      <circle cx="6" cy="-35" r="0.8" fill="white" />
      {/* Glasses overlay */}
      {glasses && (
        <>
          <rect x="-9" y="-38" width="7" height="6" rx="2" fill="none" stroke="#475569" strokeWidth="1.5" />
          <rect x="2" y="-38" width="7" height="6" rx="2" fill="none" stroke="#475569" strokeWidth="1.5" />
          <line x1="-2" y1="-35" x2="2" y2="-35" stroke="#475569" strokeWidth="1" />
        </>
      )}
      {/* Eyebrows */}
      <path d="M -8 -39 Q -5 -42 -2 -39" stroke={hair} strokeWidth="1.5" fill="none" strokeLinecap="round" />
      <path d="M 2 -39 Q 5 -42 8 -39" stroke={hair} strokeWidth="1.5" fill="none" strokeLinecap="round" />
      {/* Nose */}
      <ellipse cx="0" cy="-28" rx="2" ry="1.5" fill={skin} stroke="#D4A574" strokeWidth="0.5" />
      {/* Smile */}
      <path d="M -4 -24 Q 0 -20 4 -24" stroke="#C47A4A" strokeWidth="1.5" fill="none" strokeLinecap="round" />
      {/* Beard */}
      {beard && (
        <path d="M -5 -22 Q 0 -16 5 -22" fill="#2A1A0A" opacity="0.7" />
      )}

      {/* Working pulse rings */}
      {isWorking && !reduced && (
        <>
          <motion.circle
            cx="0" cy="-20" r="20"
            fill="none" stroke={labelColor} strokeWidth="1.5"
            animate={{ r: [20, 35], opacity: [0.6, 0] }}
            transition={{ duration: 1.0, repeat: Infinity, ease: "easeOut" }}
          />
          <motion.circle
            cx="0" cy="-20" r="20"
            fill="none" stroke={labelColor} strokeWidth="1"
            animate={{ r: [20, 42], opacity: [0.3, 0] }}
            transition={{ duration: 1.0, repeat: Infinity, ease: "easeOut", delay: 0.35 }}
          />
        </>
      )}

      {/* Label pill – positioned lower to avoid wall overlap */}
      <rect x="-28" y="-68" width="56" height="16" rx="8"
        fill="rgba(6,10,18,0.90)" stroke={labelColor} strokeWidth="1.5" />
      {/* Arrow pointer down */}
      <polygon
        points="-4,-52 4,-52 0,-46"
        fill="rgba(6,10,18,0.90)"
        stroke={labelColor}
        strokeWidth="1"
      />
      <text
        x="0" y="-57"
        textAnchor="middle" fontSize="9" fill={labelColor}
        fontWeight="800" letterSpacing="0.5"
        style={{ pointerEvents: "none" }}
      >
        {label}
      </text>
    </g>
  );
}

// ─── DocFly ───────────────────────────────────────────────────────────────────

function DocFly({
  from, to, color = "#F1F5F9", delay = 0,
}: {
  from: { x: number; y: number };
  to: { x: number; y: number };
  color?: string;
  delay?: number;
}) {
  return (
    <motion.g
      initial={{ x: from.x, y: from.y, opacity: 0, scale: 0.3 }}
      animate={{
        x: [from.x, (from.x + to.x) / 2, to.x],
        y: [from.y, Math.min(from.y, to.y) - 40, to.y],
        opacity: [0, 1, 1, 0],
        scale: [0.3, 1, 1, 0.5],
      }}
      transition={{ duration: 2.0, ease: "easeInOut", delay }}
    >
      <rect x="-12" y="-16" width="24" height="32" rx="3" fill={color} opacity="0.95" />
      <line x1="-8" y1="-10" x2="8" y2="-10" stroke="#94A3B8" strokeWidth="1.5" />
      <line x1="-8" y1="-5" x2="8" y2="-5" stroke="#94A3B8" strokeWidth="1.5" />
      <line x1="-8" y1="0" x2="4" y2="0" stroke="#94A3B8" strokeWidth="1.5" />
      <line x1="-8" y1="5" x2="7" y2="5" stroke="#94A3B8" strokeWidth="1.5" />
      <rect x="3" y="10" width="8" height="8" rx="1" fill="#EF4444" opacity="0.7" />
    </motion.g>
  );
}

// ─── Waveform Bars ────────────────────────────────────────────────────────────

function WaveformBars({ visible, reduced }: { visible: boolean; reduced: boolean }) {
  if (!visible || reduced) return null;

  const kotibCenter = iso(1.5, 2.8);

  return (
    <g>
      {[...Array(10)].map((_, i) => (
        <motion.rect
          key={i}
          x={kotibCenter.x - 55 + i * 12}
          y={kotibCenter.y}
          width="8"
          height="16"
          rx="3"
          fill="#0EA5E9"
          opacity="0.75"
          style={{ originY: 1, transformBox: "fill-box" }}
          animate={{ scaleY: [0.2, 1, 0.4, 0.8, 0.2] }}
          transition={{
            duration: 0.7,
            repeat: Infinity,
            delay: i * 0.08,
            ease: "easeInOut",
          }}
        />
      ))}
    </g>
  );
}

// ─── Role Colors ──────────────────────────────────────────────────────────────

const ROLES = {
  kotib: {
    suit: "#0EA5E9", skin: "#C68642", hair: "#1A0A00",
    legs: "#1E3A5F", label: "YORDAMCHI", labelColor: "#38BDF8",
    glasses: true, beard: false, hairStyle: "short" as const,
  },
  teruvchi: {
    suit: "#6366F1", skin: "#FDBCB4", hair: "#8B2500",
    legs: "#312E81", label: "KOTIB", labelColor: "#818CF8",
    glasses: false, beard: false, hairStyle: "long" as const,
  },
  tahlilchi: {
    suit: "#8B5CF6", skin: "#D4956A", hair: "#1C1C1C",
    legs: "#4C1D95", label: "TAHLILCHI", labelColor: "#A78BFA",
    glasses: false, beard: true, hairStyle: "short" as const,
  },
  devonxona: {
    suit: "#0D9488", skin: "#C8A882", hair: "#2C1000",
    legs: "#134E4A", label: "DEVONXONA", labelColor: "#2DD4BF",
    glasses: false, beard: false, hairStyle: "bun" as const,
  },
};

// ─── Mic Button ───────────────────────────────────────────────────────────────

function formatTime(secs: number) {
  const m = Math.floor(secs / 60).toString().padStart(2, "0");
  const s = (secs % 60).toString().padStart(2, "0");
  return `${m}:${s}`;
}

interface MicButtonProps {
  stage: OfficeStage;
  onStart: () => Promise<void>;
  onStop: () => Promise<void>;
  onReset: () => void;
  elapsedSeconds: number;
}

function MicButton({ stage, onStart, onStop, onReset, elapsedSeconds }: MicButtonProps) {
  const [busy, setBusy] = useState(false);

  const handleClick = async () => {
    if (busy) return;
    setBusy(true);
    try {
      if (stage === "idle" || stage === "error") await onStart();
      else if (stage === "recording") await onStop();
      else if (stage === "done") onReset();
    } finally {
      setBusy(false);
    }
  };

  const isLoading = stage === "uploading" || stage === "transcribing" || stage === "summarizing" || busy;

  if (isLoading) {
    return (
      <div
        className="w-14 h-14 rounded-full bg-slate-700/80 border border-slate-500/40 flex items-center justify-center cursor-not-allowed"
        style={{ boxShadow: "0 0 20px rgba(100,116,139,0.35)" }}
      >
        <Loader2 className="w-6 h-6 text-slate-400 animate-spin" />
      </div>
    );
  }

  if (stage === "done") {
    return (
      <button
        onClick={onReset}
        aria-label="Qayta boshlash"
        className="w-12 h-12 rounded-full bg-emerald-500/20 hover:bg-emerald-500/30 border border-emerald-500/40 flex items-center justify-center transition-colors"
        style={{ boxShadow: "0 0 20px rgba(16,185,129,0.35)" }}
      >
        <CheckCircle2 className="w-5 h-5 text-emerald-400" />
      </button>
    );
  }

  if (stage === "error") {
    return (
      <button
        onClick={handleClick}
        aria-label="Qayta urinish"
        className="w-12 h-12 rounded-full bg-red-500/20 hover:bg-red-500/30 border border-red-500/40 flex items-center justify-center transition-colors"
        style={{ boxShadow: "0 0 20px rgba(239,68,68,0.35)" }}
      >
        <RotateCcw className="w-5 h-5 text-red-400" />
      </button>
    );
  }

  if (stage === "recording") {
    return (
      <div className="flex flex-col items-center gap-1">
        <div className="relative">
          <motion.div
            className="absolute -inset-3 rounded-full bg-red-500/20"
            animate={{ scale: [1, 1.5, 1], opacity: [0.6, 0, 0.6] }}
            transition={{ duration: 1.2, repeat: Infinity }}
          />
          <motion.div
            className="absolute -inset-5 rounded-full bg-red-500/10"
            animate={{ scale: [1, 1.6, 1], opacity: [0.3, 0, 0.3] }}
            transition={{ duration: 1.2, repeat: Infinity, delay: 0.3 }}
          />
          <button
            onClick={handleClick}
            aria-label="Ovoz yozishni to'xtatish"
            className="relative w-14 h-14 rounded-full bg-red-500 hover:bg-red-400 flex items-center justify-center transition-colors"
            style={{ boxShadow: "0 0 20px rgba(239,68,68,0.6)" }}
          >
            <StopCircle className="w-6 h-6 text-white" />
          </button>
        </div>
        <span className="text-[10px] text-red-400 font-mono font-semibold tabular-nums mt-1">
          {formatTime(elapsedSeconds)}
        </span>
      </div>
    );
  }

  return (
    <div className="relative">
      <motion.div
        className="absolute -inset-2 rounded-full bg-sky-500/20"
        animate={{ scale: [1, 1.4, 1], opacity: [0.4, 0, 0.4] }}
        transition={{ duration: 2, repeat: Infinity }}
      />
      <button
        onClick={handleClick}
        aria-label="Ovoz yozishni boshlash"
        className="relative w-14 h-14 rounded-full bg-sky-500 hover:bg-sky-400 flex items-center justify-center transition-colors"
        style={{ boxShadow: "0 0 20px rgba(14,165,233,0.5)" }}
      >
        <Mic className="w-6 h-6 text-white" />
      </button>
    </div>
  );
}

// ─── Character Positions ──────────────────────────────────────────────────────

const KOTIB_POS: Record<OfficeStage, [number, number]> = {
  idle:         [iso(1.1, 1.7).x, iso(1.1, 1.7).y],
  recording:    [iso(2.7, 0.85).x, iso(2.7, 0.85).y],
  uploading:    [iso(1.1, 1.7).x, iso(1.1, 1.7).y],
  transcribing: [iso(1.1, 1.7).x, iso(1.1, 1.7).y],
  summarizing:  [iso(1.1, 1.7).x, iso(1.1, 1.7).y],
  done:         [iso(1.1, 1.7).x, iso(1.1, 1.7).y],
  error:        [iso(1.1, 1.7).x, iso(1.1, 1.7).y],
};

const TERUVCHI_POS: Record<OfficeStage, [number, number]> = {
  idle:         [iso(6.2, 1.5).x, iso(6.2, 1.5).y],
  recording:    [iso(6.2, 1.5).x, iso(6.2, 1.5).y],
  uploading:    [iso(6.2, 1.5).x, iso(6.2, 1.5).y],
  transcribing: [iso(6.0, 1.2).x, iso(6.0, 1.2).y],
  summarizing:  [iso(10.5, 1.5).x, iso(10.5, 1.5).y],
  done:         [iso(6.2, 1.5).x, iso(6.2, 1.5).y],
  error:        [iso(6.2, 1.5).x, iso(6.2, 1.5).y],
};

const TAHLILCHI_POS: Record<OfficeStage, [number, number]> = {
  idle:         [iso(11.5, 1.5).x, iso(11.5, 1.5).y],
  recording:    [iso(11.5, 1.5).x, iso(11.5, 1.5).y],
  uploading:    [iso(11.5, 1.5).x, iso(11.5, 1.5).y],
  transcribing: [iso(11.5, 1.5).x, iso(11.5, 1.5).y],
  summarizing:  [iso(11.2, 1.2).x, iso(11.2, 1.2).y],
  done:         [iso(7.0, 6.5).x, iso(7.0, 6.5).y],
  error:        [iso(11.5, 1.5).x, iso(11.5, 1.5).y],
};

const DEVONXONA_POS: Record<OfficeStage, [number, number]> = {
  idle:         [iso(16.2, 1.8).x, iso(16.2, 1.8).y],
  recording:    [iso(16.2, 1.8).x, iso(16.2, 1.8).y],
  uploading:    [iso(16.2, 1.8).x, iso(16.2, 1.8).y],
  transcribing: [iso(16.2, 1.8).x, iso(16.2, 1.8).y],
  summarizing:  [iso(16.2, 1.8).x, iso(16.2, 1.8).y],
  done:         [iso(16.0, 1.5).x, iso(16.0, 1.5).y],
  error:        [iso(16.2, 1.8).x, iso(16.2, 1.8).y],
};

// ─── Walking Character ────────────────────────────────────────────────────────

interface WalkingCharacterProps {
  role: "kotib" | "teruvchi" | "tahlilchi" | "devonxona";
  stage: OfficeStage;
  prevStage: OfficeStage;
  reduced: boolean;
}

function WalkingCharacter({ role, stage, prevStage, reduced }: WalkingCharacterProps) {
  const roleData = ROLES[role];

  const isWorking =
    (role === "kotib" && stage === "recording") ||
    (role === "teruvchi" && stage === "transcribing") ||
    (role === "tahlilchi" && stage === "summarizing") ||
    (role === "devonxona" && stage === "done");

  let animateX: number | number[];
  let animateY: number | number[];
  let duration = 1.8;
  let times: number[] | undefined;

  if (role === "kotib") {
    const cur = KOTIB_POS[stage];
    const prev = KOTIB_POS[prevStage];
    if (stage === "recording" && prevStage !== "recording") {
      const wp = [iso(2.0, 1.5).x, iso(2.0, 1.5).y];
      animateX = [prev[0], wp[0], cur[0]];
      animateY = [prev[1], wp[1], cur[1]];
      times = [0, 0.5, 1];
      duration = 2.0;
    } else if (prevStage === "recording" && stage !== "recording") {
      const wp = [iso(2.0, 1.5).x, iso(2.0, 1.5).y];
      animateX = [prev[0], wp[0], cur[0]];
      animateY = [prev[1], wp[1], cur[1]];
      times = [0, 0.5, 1];
      duration = 2.0;
    } else {
      animateX = cur[0];
      animateY = cur[1];
    }
  } else if (role === "teruvchi") {
    const cur = TERUVCHI_POS[stage];
    const prev = TERUVCHI_POS[prevStage];
    if (stage === "summarizing" && prevStage !== "summarizing") {
      animateX = [prev[0], iso(6.2, 4.0).x, iso(9.5, 4.0).x, cur[0]];
      animateY = [prev[1], iso(6.2, 4.0).y, iso(9.5, 4.0).y, cur[1]];
      times = [0, 0.3, 0.7, 1];
      duration = 3.5;
    } else if (prevStage === "summarizing" && stage !== "summarizing") {
      const prevPos = TERUVCHI_POS.summarizing;
      animateX = [prevPos[0], iso(9.5, 4.0).x, iso(6.2, 4.0).x, cur[0]];
      animateY = [prevPos[1], iso(9.5, 4.0).y, iso(6.2, 4.0).y, cur[1]];
      times = [0, 0.3, 0.7, 1];
      duration = 3.5;
    } else {
      animateX = cur[0];
      animateY = cur[1];
    }
  } else if (role === "tahlilchi") {
    const cur = TAHLILCHI_POS[stage];
    const prev = TAHLILCHI_POS[prevStage];
    if (stage === "done" && prevStage !== "done") {
      animateX = [prev[0], iso(11.5, 4.5).x, iso(7.0, 4.5).x, cur[0]];
      animateY = [prev[1], iso(11.5, 4.5).y, iso(7.0, 4.5).y, cur[1]];
      times = [0, 0.25, 0.7, 1];
      duration = 4.0;
    } else if (prevStage === "done" && stage !== "done") {
      const donePos = TAHLILCHI_POS.done;
      animateX = [donePos[0], iso(7.0, 4.5).x, iso(11.5, 4.5).x, cur[0]];
      animateY = [donePos[1], iso(7.0, 4.5).y, iso(11.5, 4.5).y, cur[1]];
      times = [0, 0.3, 0.75, 1];
      duration = 4.0;
    } else {
      animateX = cur[0];
      animateY = cur[1];
    }
  } else {
    // devonxona — stays at desk, slight lean forward when done
    const cur = DEVONXONA_POS[stage];
    const prev = DEVONXONA_POS[prevStage];
    if (cur[0] !== prev[0] || cur[1] !== prev[1]) {
      animateX = [prev[0], cur[0]];
      animateY = [prev[1], cur[1]];
      duration = 1.2;
    } else {
      animateX = cur[0];
      animateY = cur[1];
    }
  }

  const transitionConfig = times
    ? { duration, times, ease: "linear" as const }
    : { duration, ease: "easeInOut" as const };

  return (
    <motion.g
      animate={{ x: animateX, y: animateY }}
      transition={transitionConfig}
      initial={false}
    >
      <IsoCharacter
        suit={roleData.suit}
        skin={roleData.skin}
        hair={roleData.hair}
        legs={roleData.legs}
        label={roleData.label}
        labelColor={roleData.labelColor}
        isWorking={isWorking}
        reduced={reduced}
      />
    </motion.g>
  );
}

// ─── Flying Document State ────────────────────────────────────────────────────

type FlyingDoc = "kotib-to-teruvchi" | "teruvchi-to-ai" | "ai-to-deputies" | null;

// ─── Corridor Stripe (decorative, no floating text) ───────────────────────────

function CorridorStripe() {
  // Decorative centerline stripe in the corridor (ty=4)
  const stripeSegments: React.ReactNode[] = [];
  for (let tx = 0; tx < 14; tx++) {
    const A = iso(tx + 0.1, 4.48);
    const B = iso(tx + 0.9, 4.48);
    const C = iso(tx + 0.9, 4.52);
    const D = iso(tx + 0.1, 4.52);
    stripeSegments.push(
      <polygon key={tx} points={pts(A, B, C, D)}
        fill="rgba(255,255,255,0.06)" />
    );
  }
  return <>{stripeSegments}</>;
}

// ─── Zone Border Glows ────────────────────────────────────────────────────────

function ZoneBorders({ activeRoom, reduced }: { activeRoom: string | null; reduced: boolean }) {
  if (!activeRoom || reduced) return null;

  const borderConfigs: Record<string, { color: string; txRange: [number, number] }> = {
    kotib:     { color: "#0EA5E9", txRange: [0, 4] },
    teruvchi:  { color: "#6366F1", txRange: [5, 9] },
    ai:        { color: "#8B5CF6", txRange: [10, 14] },
    devonxona: { color: "#0D9488", txRange: [14, 19] },
  };

  const config = borderConfigs[activeRoom];
  if (!config) return null;

  const [txStart, txEnd] = config.txRange;
  const topLeft  = iso(txStart, 0);
  const topRight = iso(txEnd, 0);
  const botRight = iso(txEnd, 4);
  const botLeft  = iso(txStart, 4);

  return (
    <motion.polygon
      points={pts(topLeft, topRight, botRight, botLeft)}
      fill="none"
      stroke={config.color}
      strokeWidth="2"
      animate={{ opacity: [0.2, 0.6, 0.2] }}
      transition={{ duration: 1.8, repeat: Infinity }}
    />
  );
}

// ─── Main OfficeCanvas ────────────────────────────────────────────────────────

export function OfficeCanvas({
  stage,
  elapsedSeconds,
  deputies,
  onStart,
  onStop,
  onReset,
  onPdfUpload,
}: OfficeCanvasProps) {
  const reduced = useReducedMotion() ?? false;

  const [flyingDoc, setFlyingDoc] = useState<FlyingDoc>(null);
  const prevStageRef = useRef<OfficeStage>(stage);
  const [prevStage, setPrevStage] = useState<OfficeStage>(stage);
  const [pdfUploading, setPdfUploading] = useState(false);
  const pdfInputRef = useRef<HTMLInputElement>(null);

  const handlePdfClick = () => {
    pdfInputRef.current?.click();
  };

  const handlePdfFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    e.target.value = "";
    if (!onPdfUpload) {
      console.log("PDF upload:", file.name);
      return;
    }
    setPdfUploading(true);
    try {
      await onPdfUpload(file);
    } catch (err) {
      console.error("PDF upload failed:", err);
    } finally {
      setPdfUploading(false);
    }
  };

  useEffect(() => {
    const prev = prevStageRef.current;
    if (prev === stage) return;
    setPrevStage(prev);
    prevStageRef.current = stage;

    if (stage === "transcribing" && prev !== "transcribing") {
      setFlyingDoc("kotib-to-teruvchi");
    } else if (stage === "summarizing" && prev !== "summarizing") {
      setFlyingDoc("teruvchi-to-ai");
    } else if (stage === "done" && prev !== "done") {
      setFlyingDoc("ai-to-deputies");
    } else if (stage === "idle") {
      setFlyingDoc(null);
    }
  }, [stage]);

  useEffect(() => {
    if (!flyingDoc) return;
    const timer = setTimeout(() => setFlyingDoc(null), 5000);
    return () => clearTimeout(timer);
  }, [flyingDoc]);

  const activeRoom: string | null = {
    idle:         null,
    error:        null,
    recording:    "kotib",
    uploading:    "kotib",
    transcribing: "teruvchi",
    summarizing:  "ai",
    done:         "deputies",
  }[stage] ?? null;

  // Devonxona also glows when done (letters being prepared)
  const devonxonaActive = stage === "done";

  const isRecording   = stage === "recording";
  const isSummarizing = stage === "summarizing";
  const isDone        = stage === "done";

  // Mic screen position (SVG coordinates) — placed inside SVG so it scales perfectly
  // Kotib mic stand top: iso(2.7, 0.5, 1.8) ≈ (770, 110) in original viewBox
  const micX = 709, micY = 138;

  // Deputy fly targets
  const displayDeputies = deputies.slice(0, 6);
  const count = deputies.length === 0 ? 3 : displayDeputies.length;
  const totalTiles  = 14;
  const deskSpacing = totalTiles / Math.max(count, 1);

  // Fly positions
  const kotibDeskPos   = iso(1.1, 0.8);
  const teruvchiDeskPos = iso(6.2, 1.0);
  const aiDeskPos       = iso(11.5, 1.0);

  return (
    <div className="w-full h-full relative">
      {/* Hidden PDF file input */}
      <input
        ref={pdfInputRef}
        type="file"
        accept=".pdf"
        style={{ display: "none" }}
        onChange={handlePdfFileChange}
      />
      <svg
        viewBox="150 5 1280 690"
        preserveAspectRatio="xMidYMid meet"
        style={{ width: "100%", height: "100%", display: "block" }}
        xmlns="http://www.w3.org/2000/svg"
      >
        {/* SVG gradients & filters */}
        <SVGDefs />

        {/* 1. Background — covers the cropped viewport */}
        <rect x="140" y="0" width="1300" height="700" fill="#060A12" />

        {/* 2. Floor tiles */}
        <FloorGrid />

        {/* Sunlight pools from windows */}
        <SunlightPools />

        {/* Zone glow borders */}
        <ZoneBorders activeRoom={activeRoom} reduced={reduced} />

        {/* Corridor decorative stripe */}
        <CorridorStripe />

        {/* Corridor objects (plants, water cooler, printer, reception desk) */}
        <CorridorObjects />

        {/* 3. Walls */}
        <BackWall />

        {/* Ceiling light panels + floor glow pools */}
        <CeilingLights />

        {/* 4. Room labels – floor-level plaques */}
        <RoomLabels />

        {/* 5. Glass dividers */}
        <GlassDividers />

        {/* 6. Furniture */}
        <DevonxonaFurniture />
        <AIFurniture isSummarizing={isSummarizing} reduced={reduced} />
        <TeruvchiFurniture />
        <KotibFurniture isRecording={isRecording} />

        {/* 7. Deputy desks */}
        <DeputyDesks deputies={deputies} stage={stage} reduced={reduced} />

        {/* 8. Recording waveform */}
        <WaveformBars visible={isRecording} reduced={reduced} />

        {/* Deputies active glow */}
        {activeRoom === "deputies" && !reduced && (() => {
          const tl = iso(0, 5);
          const tr = iso(14, 5);
          const br = iso(14, 9);
          const bl = iso(0, 9);
          return (
            <motion.polygon
              points={pts(tl, tr, br, bl)}
              fill="none"
              stroke="#10B981"
              strokeWidth="2"
              animate={{ opacity: [0.1, 0.45, 0.1] }}
              transition={{ duration: 2, repeat: Infinity }}
            />
          );
        })()}

        {/* Devonxona active glow when done */}
        {devonxonaActive && !reduced && (() => {
          const tl = iso(14, 0);
          const tr = iso(18, 0);
          const br = iso(18, 5);
          const bl = iso(14, 5);
          return (
            <motion.polygon
              points={pts(tl, tr, br, bl)}
              fill="none"
              stroke="#0D9488"
              strokeWidth="2"
              animate={{ opacity: [0.15, 0.5, 0.15] }}
              transition={{ duration: 2.2, repeat: Infinity }}
            />
          );
        })()}

        {/* 9. Flying documents */}
        <AnimatePresence>
          {flyingDoc === "kotib-to-teruvchi" && !reduced && (
            <DocFly
              key="doc1"
              from={kotibDeskPos}
              to={teruvchiDeskPos}
              color="#BAE6FD"
            />
          )}
          {flyingDoc === "teruvchi-to-ai" && !reduced && (
            <DocFly
              key="doc2"
              from={teruvchiDeskPos}
              to={aiDeskPos}
              color="#C4B5FD"
            />
          )}
          {flyingDoc === "ai-to-deputies" && !reduced &&
            (displayDeputies.length > 0 ? displayDeputies : [null, null, null]).slice(0, 3).map((dep, i) => {
              const dtx = i * deskSpacing + 0.4;
              const dty = 5.2;
              const depPos = iso(dtx + 0.9, dty + 0.5);
              return (
                <DocFly
                  key={dep ? `dep-doc-${dep.id}` : `dep-placeholder-${i}`}
                  from={aiDeskPos}
                  to={depPos}
                  delay={i * 0.4}
                  color="#6EE7B7"
                />
              );
            })}
        </AnimatePresence>

        {/* 10. Characters */}
        {!reduced && (
          <>
            <WalkingCharacter role="devonxona" stage={stage} prevStage={prevStage} reduced={reduced} />
            <WalkingCharacter role="tahlilchi" stage={stage} prevStage={prevStage} reduced={reduced} />
            <WalkingCharacter role="teruvchi"  stage={stage} prevStage={prevStage} reduced={reduced} />
            <WalkingCharacter role="kotib"     stage={stage} prevStage={prevStage} reduced={reduced} />
          </>
        )}
        {reduced && (
          <>
            {(() => {
              const [kx, ky] = KOTIB_POS[stage];
              const [tx2, ty2] = TERUVCHI_POS[stage];
              const [ax, ay] = TAHLILCHI_POS[stage];
              const [dx, dy] = DEVONXONA_POS[stage];
              return (
                <>
                  <g transform={`translate(${kx},${ky})`}>
                    <IsoCharacter {...ROLES.kotib} reduced />
                  </g>
                  <g transform={`translate(${tx2},${ty2})`}>
                    <IsoCharacter {...ROLES.teruvchi} reduced />
                  </g>
                  <g transform={`translate(${ax},${ay})`}>
                    <IsoCharacter {...ROLES.tahlilchi} reduced />
                  </g>
                  <g transform={`translate(${dx},${dy})`}>
                    <IsoCharacter {...ROLES.devonxona} reduced />
                  </g>
                </>
              );
            })()}
          </>
        )}

        {/* 11. Bottom label — within cropped viewport y≈648 */}
        <text
          x="780" y="685"
          textAnchor="middle" fontSize="8" fill="rgba(255,255,255,0.12)"
          fontWeight="600" letterSpacing="3"
          style={{ pointerEvents: "none" }}
        >
          TOSHKENT VILOYATI HOKIMLIGI — VIRTUAL OFIS
        </text>
        {/* Mic button — inside SVG so it scales with the scene */}
        <foreignObject
          x={micX - 50}
          y={micY - 55}
          width="100"
          height="110"
          overflow="visible"
        >
          <div
            // @ts-expect-error xmlns required for SVG foreignObject
            xmlns="http://www.w3.org/1999/xhtml"
            style={{ display: "flex", alignItems: "center", justifyContent: "center", width: "100px" }}
          >
            <MicButton
              stage={stage}
              onStart={onStart}
              onStop={onStop}
              onReset={onReset}
              elapsedSeconds={elapsedSeconds}
            />
          </div>
        </foreignObject>

        {/* PDF Upload button — Devonxona desk area */}
        {(stage === "idle" || stage === "done") && (() => {
          const pdfPos = iso(16.3, 0.5);
          return (
            <foreignObject
              x={pdfPos.x - 45}
              y={pdfPos.y - 18}
              width="90"
              height="36"
              overflow="visible"
            >
              <div
                // @ts-expect-error xmlns required for SVG foreignObject
                xmlns="http://www.w3.org/1999/xhtml"
                style={{ display: "flex", alignItems: "center", justifyContent: "center" }}
              >
                <button
                  onClick={handlePdfClick}
                  disabled={pdfUploading}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: "4px",
                    padding: "4px 10px",
                    borderRadius: "6px",
                    border: "1px solid rgba(45,212,191,0.45)",
                    background: "rgba(13,148,136,0.18)",
                    color: "#2DD4BF",
                    fontSize: "10px",
                    fontWeight: "700",
                    cursor: pdfUploading ? "not-allowed" : "pointer",
                    letterSpacing: "0.5px",
                    opacity: pdfUploading ? 0.6 : 1,
                    whiteSpace: "nowrap",
                  }}
                >
                  {pdfUploading ? "⏳" : "📄"} PDF
                </button>
              </div>
            </foreignObject>
          );
        })()}
      </svg>
    </div>
  );
}
