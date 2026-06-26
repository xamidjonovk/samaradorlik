// @ts-nocheck — verbatim-ported three.js/@react-three/fiber scene. R3F v9 augments
// React.JSX, but this project's tsconfig (jsx: preserve) checks intrinsic three
// elements (<mesh>/<group>/…) against the global JSX namespace which React 19 no
// longer populates with them. The scene is vendored 3D code; skip type-checking it.
"use client";

import { useRef, useState, useEffect, useMemo, Suspense } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { Html } from "@react-three/drei";
import * as THREE from "three";
import { Mic, StopCircle, Loader2, RotateCcw, FileText } from "lucide-react";
import type { OfficeStage } from "./useOfficeStore";
import type { Deputy, Recording } from "@vo/lib/types";

// ─── Props ────────────────────────────────────────────────────────────────────

interface OfficeCanvasProps {
  stage: OfficeStage;
  elapsedSeconds: number;
  deputies: Deputy[];
  recording?: Recording | null;
  onStart: () => Promise<void>;
  onStop: () => Promise<void>;
  onReset: () => void;
  onPdfUpload?: (file: File) => Promise<void>;
}

function formatTime(secs: number) {
  const m = Math.floor(secs / 60).toString().padStart(2, "0");
  const s = (secs % 60).toString().padStart(2, "0");
  return `${m}:${s}`;
}

type ActiveRoom = "yordamchi" | "kotib" | "ai" | "devon" | "none";

function getActiveRoom(stage: OfficeStage): ActiveRoom {
  switch (stage) {
    case "recording":    return "yordamchi";
    case "uploading":    return "yordamchi";
    case "transcribing": return "kotib";
    case "summarizing":  return "ai";
    case "done":         return "devon";
    default:             return "none";
  }
}

// ─── Modern Government Daytime Palette ────────────────────────────────────────
//
// Inspired by modern state institution interiors:
// — Light beige/cream walls
// — White marble floors with subtle veining
// — Polished wood accents (warm walnut)
// — Brand accents: navy blue (#1E40AF) + gold (#D97706)
// — Bright natural light from large windows

const COLORS = {
  // Walls and surfaces
  wallCream:     "#F4EFE6",
  wallWarm:      "#EDE5D3",
  wallSoft:      "#E8DFCC",
  baseboard:     "#8B7355",

  // Floor (marble)
  marbleLight:   "#F8F6F1",
  marbleMid:     "#E9E4D8",
  marbleDark:    "#D7CFBD",

  // Wood
  walnutDark:    "#5C3A1E",
  walnutMid:     "#8B5A2B",
  walnutLight:   "#B07840",
  oakLight:      "#D4A574",

  // Carpet (deputies wing)
  carpetWarm:    "#C8B89A",
  carpetMid:     "#B5A380",

  // Metals
  brassGold:     "#C9A66B",
  chromeSilver:  "#B8C2CC",
  darkMetal:     "#2D3748",

  // Brand
  navyBlue:      "#1E3A8A",
  navyLight:     "#3B82F6",
  goldAccent:    "#D97706",
  emeraldDeep:   "#047857",
  emeraldLight:  "#10B981",

  // Room accents
  yordamchiCol:  "#1E40AF",
  kotibCol:      "#4338CA",
  aiCol:         "#7C3AED",
  devonCol:      "#0F766E",
};

// ─── Stage-based character positions ─────────────────────────────────────────

const YORDAMCHI_POS: Record<OfficeStage, [number, number, number]> = {
  idle:         [4,  0,  6],
  recording:    [4,  0,  3.5],
  uploading:    [4,  0,  5],
  transcribing: [4,  0,  6],
  summarizing:  [4,  0,  6],
  done:         [4,  0,  6],
  error:        [4,  0,  7],
};
const KOTIB_POS: Record<OfficeStage, [number, number, number]> = {
  idle:         [13, 0,  6],
  recording:    [13, 0,  6],
  uploading:    [13, 0,  6],
  transcribing: [12, 0,  3.5],
  summarizing:  [14, 0,  8],
  done:         [13, 0,  6],
  error:        [13, 0,  6],
};
const AI_POS: Record<OfficeStage, [number, number, number]> = {
  idle:         [21, 0,  6],
  recording:    [21, 0,  6],
  uploading:    [21, 0,  6],
  transcribing: [21, 0,  6],
  summarizing:  [21, 0,  3.5],
  done:         [17, 0, 17],
  error:        [21, 0,  6],
};
const DEVON_POS: Record<OfficeStage, [number, number, number]> = {
  idle:         [29, 0,  6],
  recording:    [29, 0,  6],
  uploading:    [29, 0,  6],
  transcribing: [29, 0,  6],
  summarizing:  [29, 0,  6],
  done:         [29, 0,  4],
  error:        [29, 0,  6],
};

// Character scale
const CHAR_SCALE = 1.3;

// ─── Ceiling/Pendant light ────────────────────────────────────────────────────

function CeilingLight({ position, color, intensity = 1.0 }: { position: [number, number, number]; color: string; intensity?: number }) {
  const ref = useRef<THREE.Mesh>(null);
  useFrame((state) => {
    if (ref.current) {
      const mat = ref.current.material as THREE.MeshStandardMaterial;
      mat.emissiveIntensity = intensity * (0.9 + Math.sin(state.clock.elapsedTime * 0.3 + position[0]) * 0.1);
    }
  });
  return (
    <group position={position}>
      <mesh position={[0, 0, 0]}>
        <boxGeometry args={[1.6, 0.06, 0.5]} />
        <meshStandardMaterial color="#3F4854" roughness={0.4} metalness={0.7} />
      </mesh>
      <mesh ref={ref} position={[0, -0.04, 0]}>
        <boxGeometry args={[1.45, 0.02, 0.42]} />
        <meshStandardMaterial color="#FFFBEB" emissive={color} emissiveIntensity={intensity} toneMapped={false} />
      </mesh>
      <pointLight position={[0, -0.5, 0]} color={color} intensity={intensity * 4} distance={10} decay={2} />
    </group>
  );
}

// ─── PulseRing ────────────────────────────────────────────────────────────────

function PulseRing({ color }: { color: string }) {
  const ref = useRef<THREE.Mesh>(null);
  useFrame((state) => {
    if (ref.current) {
      const t = (state.clock.elapsedTime * 1.8) % 1;
      ref.current.scale.setScalar(1 + t * 2.2);
      (ref.current.material as THREE.MeshBasicMaterial).opacity = (1 - t) * 0.6;
    }
  });
  return (
    <mesh ref={ref} position={[0, 0.04, 0]} rotation={[-Math.PI / 2, 0, 0]}>
      <ringGeometry args={[0.4, 0.55, 32]} />
      <meshBasicMaterial color={color} transparent opacity={0.6} side={THREE.DoubleSide} depthWrite={false} />
    </mesh>
  );
}

// ─── BIG Room Label ───────────────────────────────────────────────────────────

function RoomLabel({ position, text, color }: { position: [number, number, number]; text: string; color: string }) {
  return (
    <Html position={position} center distanceFactor={18} zIndexRange={[10, 10]}>
      <div style={{
        background: "rgba(255,255,255,0.96)",
        border: `1.5px solid ${color}`,
        borderRadius: "8px",
        padding: "6px 14px",
        color,
        fontSize: "15px",
        fontWeight: "800",
        letterSpacing: "1.8px",
        whiteSpace: "nowrap",
        userSelect: "none",
        pointerEvents: "none",
        boxShadow: `0 6px 24px ${color}40, 0 2px 8px rgba(0,0,0,0.12)`,
        textShadow: "none",
      }}>
        {text}
      </div>
    </Html>
  );
}

// ─── Marble Floor with veining ────────────────────────────────────────────────

function MarbleFloor({ position, width, depth }: { position: [number, number, number]; width: number; depth: number }) {
  const tileSize = 3;
  const cols = Math.ceil(width / tileSize);
  const rows = Math.ceil(depth / tileSize);
  const tiles: JSX.Element[] = [];
  for (let c = 0; c < cols; c++) {
    for (let r = 0; r < rows; r++) {
      const hash = (c * 7 + r * 13) % 3;
      const color = hash === 0 ? COLORS.marbleLight : hash === 1 ? COLORS.marbleMid : COLORS.marbleDark;
      tiles.push(
        <mesh
          key={`${c}-${r}`}
          position={[position[0] + c * tileSize, position[1], position[2] + r * tileSize]}
          rotation={[-Math.PI / 2, 0, 0]}
          receiveShadow
        >
          <planeGeometry args={[tileSize - 0.05, tileSize - 0.05]} />
          <meshStandardMaterial color={color} roughness={0.25} metalness={0.05} />
        </mesh>
      );
    }
  }
  return <group>{tiles}</group>;
}

// ─── Carpet ───────────────────────────────────────────────────────────────────

function Carpet({ position, width, depth, color }: { position: [number, number, number]; width: number; depth: number; color: string }) {
  return (
    <mesh position={position} rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
      <planeGeometry args={[width, depth]} />
      <meshStandardMaterial color={color} roughness={0.95} />
    </mesh>
  );
}

// ─── Chair (executive style) ─────────────────────────────────────────────────

function Chair({ position, color = "#1A2540" }: { position: [number, number, number]; color?: string }) {
  return (
    <group position={position}>
      <mesh position={[0, 0.48, 0]} castShadow>
        <boxGeometry args={[0.78, 0.12, 0.78]} />
        <meshStandardMaterial color={color} roughness={0.55} metalness={0.05} />
      </mesh>
      <mesh position={[0, 1.0, -0.33]} castShadow>
        <boxGeometry args={[0.78, 0.95, 0.1]} />
        <meshStandardMaterial color={color} roughness={0.55} metalness={0.05} />
      </mesh>
      <mesh position={[-0.42, 0.7, 0]}>
        <boxGeometry args={[0.07, 0.07, 0.58]} />
        <meshStandardMaterial color={COLORS.darkMetal} metalness={0.7} roughness={0.3} />
      </mesh>
      <mesh position={[0.42, 0.7, 0]}>
        <boxGeometry args={[0.07, 0.07, 0.58]} />
        <meshStandardMaterial color={COLORS.darkMetal} metalness={0.7} roughness={0.3} />
      </mesh>
      <mesh position={[0, 0.22, 0]}>
        <cylinderGeometry args={[0.05, 0.09, 0.44, 10]} />
        <meshStandardMaterial color={COLORS.chromeSilver} metalness={0.85} roughness={0.15} />
      </mesh>
      {[0, 72, 144, 216, 288].map((deg, i) => (
        <mesh key={i} position={[Math.cos(deg * Math.PI / 180) * 0.38, 0.04, Math.sin(deg * Math.PI / 180) * 0.38]}>
          <boxGeometry args={[0.13, 0.05, 0.36]} />
          <meshStandardMaterial color={COLORS.darkMetal} metalness={0.7} roughness={0.3} />
        </mesh>
      ))}
    </group>
  );
}

// ─── Executive Desk ──────────────────────────────────────────────────────────

function Desk({
  position,
  accentColor = COLORS.navyLight,
  rotation = 0,
  width = 2.6,
}: {
  position: [number, number, number];
  accentColor?: string;
  rotation?: number;
  width?: number;
}) {
  return (
    <group position={position} rotation={[0, rotation, 0]}>
      {/* Wood panels */}
      <mesh position={[-width / 2 + 0.4, 0.36, 0]} castShadow receiveShadow>
        <boxGeometry args={[0.78, 0.72, 1.3]} />
        <meshStandardMaterial color={COLORS.walnutMid} roughness={0.55} metalness={0.08} />
      </mesh>
      <mesh position={[width / 2 - 0.4, 0.36, 0]} castShadow receiveShadow>
        <boxGeometry args={[0.78, 0.72, 1.3]} />
        <meshStandardMaterial color={COLORS.walnutMid} roughness={0.55} metalness={0.08} />
      </mesh>
      {/* Wood top */}
      <mesh position={[0, 0.74, 0]} castShadow receiveShadow>
        <boxGeometry args={[width, 0.07, 1.3]} />
        <meshStandardMaterial color={COLORS.walnutDark} roughness={0.4} metalness={0.15} />
      </mesh>
      {/* Front trim accent */}
      <mesh position={[0, 0.74, 0.66]}>
        <boxGeometry args={[width, 0.04, 0.02]} />
        <meshStandardMaterial color={COLORS.brassGold} metalness={0.85} roughness={0.3} />
      </mesh>
      {/* Monitor stand */}
      <mesh position={[0, 0.92, -0.4]}>
        <boxGeometry args={[0.13, 0.36, 0.13]} />
        <meshStandardMaterial color={COLORS.darkMetal} metalness={0.6} roughness={0.4} />
      </mesh>
      {/* Monitor frame */}
      <mesh position={[0, 1.25, -0.4]} castShadow>
        <boxGeometry args={[1.5, 0.88, 0.07]} />
        <meshStandardMaterial color="#1A1F2C" roughness={0.4} metalness={0.4} />
      </mesh>
      {/* Screen */}
      <mesh position={[0, 1.27, -0.36]}>
        <boxGeometry args={[1.38, 0.74, 0.01]} />
        <meshStandardMaterial color={accentColor} emissive={accentColor} emissiveIntensity={0.4} roughness={0} toneMapped={false} />
      </mesh>
      {/* Keyboard */}
      <mesh position={[0, 0.78, 0.1]}>
        <boxGeometry args={[1.0, 0.03, 0.36]} />
        <meshStandardMaterial color="#2A323F" roughness={0.6} />
      </mesh>
      {/* Mouse */}
      <mesh position={[0.62, 0.775, 0.18]}>
        <boxGeometry args={[0.17, 0.025, 0.27]} />
        <meshStandardMaterial color="#1F2937" roughness={0.5} />
      </mesh>
      {/* Documents */}
      <mesh position={[-0.78, 0.775, 0.22]}>
        <boxGeometry args={[0.38, 0.014, 0.3]} />
        <meshStandardMaterial color="#FFFFFF" roughness={0.85} />
      </mesh>
      <mesh position={[-0.78, 0.79, 0.22]}>
        <boxGeometry args={[0.36, 0.005, 0.28]} />
        <meshStandardMaterial color="#F9FAFB" roughness={0.85} />
      </mesh>
      {/* Coffee mug */}
      <mesh position={[0.78, 0.83, 0.28]} castShadow>
        <cylinderGeometry args={[0.07, 0.06, 0.13, 12]} />
        <meshStandardMaterial color="#FFFFFF" roughness={0.4} />
      </mesh>
      {/* Mug handle */}
      <mesh position={[0.84, 0.83, 0.28]}>
        <torusGeometry args={[0.045, 0.012, 6, 10, Math.PI]} />
        <meshStandardMaterial color="#FFFFFF" roughness={0.4} />
      </mesh>
      {/* Pen holder */}
      <mesh position={[0.4, 0.83, -0.15]}>
        <cylinderGeometry args={[0.05, 0.06, 0.16, 8]} />
        <meshStandardMaterial color={COLORS.brassGold} metalness={0.8} roughness={0.3} />
      </mesh>
      {/* Desk lamp */}
      <mesh position={[-0.85, 0.78, -0.3]}>
        <cylinderGeometry args={[0.08, 0.1, 0.04, 10]} />
        <meshStandardMaterial color={COLORS.brassGold} metalness={0.85} roughness={0.25} />
      </mesh>
      <mesh position={[-0.85, 0.96, -0.3]}>
        <cylinderGeometry args={[0.02, 0.02, 0.32, 6]} />
        <meshStandardMaterial color={COLORS.brassGold} metalness={0.85} />
      </mesh>
      <mesh position={[-0.85, 1.16, -0.18]} rotation={[Math.PI / 4, 0, 0]}>
        <cylinderGeometry args={[0.12, 0.09, 0.18, 12]} />
        <meshStandardMaterial color={COLORS.brassGold} metalness={0.85} roughness={0.25} />
      </mesh>
    </group>
  );
}

// ─── Server Rack ──────────────────────────────────────────────────────────────

function ServerRack({ position }: { position: [number, number, number] }) {
  const ledRef = useRef<THREE.Mesh>(null);
  useFrame((state) => {
    if (ledRef.current) {
      const mat = ledRef.current.material as THREE.MeshStandardMaterial;
      mat.emissiveIntensity = 0.8 + Math.sin(state.clock.elapsedTime * 3.2) * 0.4;
    }
  });
  return (
    <group position={position}>
      <mesh castShadow receiveShadow>
        <boxGeometry args={[0.9, 2.4, 0.7]} />
        <meshStandardMaterial color="#1F2937" roughness={0.4} metalness={0.6} />
      </mesh>
      <mesh position={[0, 0, 0.36]}>
        <boxGeometry args={[0.9, 2.4, 0.02]} />
        <meshStandardMaterial color="#0F172A" metalness={0.7} roughness={0.3} />
      </mesh>
      {[0.85, 0.55, 0.25, -0.05, -0.35, -0.65].map((y, i) => (
        <mesh key={i} position={[0, y, 0.37]}>
          <boxGeometry args={[0.76, 0.22, 0.012]} />
          <meshStandardMaterial color="#1E293B" emissive={[COLORS.aiCol, COLORS.navyLight, COLORS.emeraldLight][i % 3]} emissiveIntensity={0.5} />
        </mesh>
      ))}
      {[0.85, 0.55, 0.25, -0.05, -0.35, -0.65].map((y, i) => (
        <mesh key={`led-${i}`} position={[0.32, y, 0.38]}>
          <sphereGeometry args={[0.028, 6, 6]} />
          <meshStandardMaterial color={i % 2 === 0 ? "#4ADE80" : "#60A5FA"} emissive={i % 2 === 0 ? "#4ADE80" : "#60A5FA"} emissiveIntensity={1.2} toneMapped={false} />
        </mesh>
      ))}
      <mesh ref={ledRef} position={[0, 1.22, 0.38]}>
        <boxGeometry args={[0.74, 0.04, 0.012]} />
        <meshStandardMaterial color="#A78BFA" emissive="#A78BFA" emissiveIntensity={1.2} toneMapped={false} />
      </mesh>
    </group>
  );
}

// ─── Bookshelf ────────────────────────────────────────────────────────────────

function Bookshelf({ position, height = 2.4 }: { position: [number, number, number]; height?: number }) {
  const bookColors = ["#1E40AF", "#7C2D12", "#065F46", "#92400E", "#831843", "#0F172A", "#1E3A8A"];
  return (
    <group position={position}>
      <mesh castShadow receiveShadow>
        <boxGeometry args={[2.0, height, 0.46]} />
        <meshStandardMaterial color={COLORS.walnutDark} roughness={0.65} />
      </mesh>
      <mesh position={[0, 0, -0.21]}>
        <boxGeometry args={[1.85, height - 0.15, 0.02]} />
        <meshStandardMaterial color="#3E2A14" roughness={0.9} />
      </mesh>
      {/* Shelves */}
      {[height / 2 - 0.15, height * 0.15, -height * 0.2, -height * 0.45].map((y) => (
        <mesh key={y} position={[0, y - 0.27, 0.05]}>
          <boxGeometry args={[1.9, 0.04, 0.4]} />
          <meshStandardMaterial color={COLORS.walnutLight} roughness={0.5} />
        </mesh>
      ))}
      {/* Books */}
      {[height / 2 - 0.15, height * 0.15, -height * 0.2].map((y, row) =>
        bookColors.slice(0, 6).map((c, i) => (
          <mesh key={`${row}-${i}`} position={[-0.72 + i * 0.29, y, 0.14]} castShadow>
            <boxGeometry args={[0.23, 0.5 + ((i * 7 + row) % 5) * 0.04, 0.28]} />
            <meshStandardMaterial color={c} roughness={0.8} />
          </mesh>
        ))
      )}
    </group>
  );
}

// ─── Plant ────────────────────────────────────────────────────────────────────

function Plant({ position, tall = false }: { position: [number, number, number]; tall?: boolean }) {
  const h = tall ? 1.5 : 0.95;
  return (
    <group position={position}>
      <mesh position={[0, 0.24, 0]} castShadow>
        <cylinderGeometry args={[0.26, 0.18, 0.48, 14]} />
        <meshStandardMaterial color="#A0826D" roughness={0.85} />
      </mesh>
      <mesh position={[0, 0.49, 0]}>
        <torusGeometry args={[0.27, 0.025, 8, 16]} />
        <meshStandardMaterial color="#8B6F47" roughness={0.6} />
      </mesh>
      {tall ? (
        <>
          <mesh position={[0, h * 0.55, 0]}>
            <cylinderGeometry args={[0.04, 0.055, h * 0.95, 6]} />
            <meshStandardMaterial color="#3F6B1E" roughness={0.9} />
          </mesh>
          <mesh position={[0, h, 0]} castShadow>
            <sphereGeometry args={[0.48, 14, 10]} />
            <meshStandardMaterial color="#15803D" roughness={0.85} />
          </mesh>
          <mesh position={[0.3, h * 0.85, 0.1]} castShadow>
            <sphereGeometry args={[0.28, 10, 8]} />
            <meshStandardMaterial color="#16A34A" roughness={0.85} />
          </mesh>
          <mesh position={[-0.3, h * 0.8, -0.1]}>
            <sphereGeometry args={[0.24, 10, 8]} />
            <meshStandardMaterial color="#22C55E" roughness={0.85} />
          </mesh>
        </>
      ) : (
        <>
          <mesh position={[0, h, 0]} castShadow>
            <sphereGeometry args={[0.42, 12, 10]} />
            <meshStandardMaterial color="#15803D" roughness={0.85} />
          </mesh>
          <mesh position={[0.22, h * 0.85, 0.1]}>
            <sphereGeometry args={[0.24, 10, 8]} />
            <meshStandardMaterial color="#16A34A" roughness={0.85} />
          </mesh>
        </>
      )}
    </group>
  );
}

// ─── Water Cooler ─────────────────────────────────────────────────────────────

function WaterCooler({ position }: { position: [number, number, number] }) {
  return (
    <group position={position}>
      <mesh position={[0, 0.74, 0]} castShadow>
        <boxGeometry args={[0.44, 1.48, 0.44]} />
        <meshStandardMaterial color={COLORS.wallSoft} roughness={0.3} metalness={0.2} />
      </mesh>
      <mesh position={[0, 1.62, 0]}>
        <cylinderGeometry args={[0.17, 0.17, 0.55, 14]} />
        <meshStandardMaterial color="#DBEAFE" transparent opacity={0.6} roughness={0.05} metalness={0.1} />
      </mesh>
      <mesh position={[-0.09, 0.55, 0.23]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.035, 0.035, 0.06, 8]} />
        <meshStandardMaterial color={COLORS.navyLight} emissive={COLORS.navyLight} emissiveIntensity={0.4} />
      </mesh>
      <mesh position={[0.09, 0.55, 0.23]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.035, 0.035, 0.06, 8]} />
        <meshStandardMaterial color="#EF4444" emissive="#EF4444" emissiveIntensity={0.4} />
      </mesh>
    </group>
  );
}

// ─── Filing Cabinet ───────────────────────────────────────────────────────────

function FilingCabinet({ position }: { position: [number, number, number] }) {
  return (
    <group position={position}>
      <mesh castShadow receiveShadow>
        <boxGeometry args={[0.78, 1.4, 0.6]} />
        <meshStandardMaterial color={COLORS.walnutMid} roughness={0.55} metalness={0.05} />
      </mesh>
      {[0.46, 0.06, -0.34].map((y, i) => (
        <group key={i}>
          <mesh position={[0, y, 0.31]}>
            <boxGeometry args={[0.68, 0.32, 0.02]} />
            <meshStandardMaterial color={COLORS.walnutLight} roughness={0.4} />
          </mesh>
          <mesh position={[0, y, 0.33]}>
            <boxGeometry args={[0.26, 0.05, 0.015]} />
            <meshStandardMaterial color={COLORS.brassGold} metalness={0.85} roughness={0.25} />
          </mesh>
        </group>
      ))}
    </group>
  );
}

// ─── Whiteboard / Pinboard ────────────────────────────────────────────────────

function Whiteboard({ position, rotation = 0 }: { position: [number, number, number]; rotation?: number }) {
  return (
    <group position={position} rotation={[0, rotation, 0]}>
      <mesh castShadow>
        <boxGeometry args={[2.4, 1.5, 0.08]} />
        <meshStandardMaterial color={COLORS.walnutMid} roughness={0.5} metalness={0.1} />
      </mesh>
      <mesh position={[0, 0, 0.045]}>
        <boxGeometry args={[2.2, 1.3, 0.01]} />
        <meshStandardMaterial color="#FFFFFF" roughness={0.15} />
      </mesh>
      {[-0.4, 0, 0.4].map((y, i) => (
        <mesh key={i} position={[-0.4 + i * 0.2, y, 0.052]}>
          <boxGeometry args={[1.5 - i * 0.2, 0.014, 0.005]} />
          <meshStandardMaterial color={COLORS.navyBlue} />
        </mesh>
      ))}
      <mesh position={[0, -0.79, 0.06]}>
        <boxGeometry args={[2.2, 0.07, 0.14]} />
        <meshStandardMaterial color={COLORS.walnutDark} metalness={0.4} />
      </mesh>
    </group>
  );
}

// ─── Printer ─────────────────────────────────────────────────────────────────

function Printer({ position }: { position: [number, number, number] }) {
  return (
    <group position={position}>
      <mesh castShadow>
        <boxGeometry args={[0.86, 0.42, 0.66]} />
        <meshStandardMaterial color="#E5E7EB" roughness={0.4} metalness={0.1} />
      </mesh>
      <mesh position={[0, 0.24, 0.12]}>
        <boxGeometry args={[0.76, 0.06, 0.42]} />
        <meshStandardMaterial color="#FFFFFF" roughness={0.15} />
      </mesh>
      <mesh position={[0, 0.1, 0.34]}>
        <boxGeometry args={[0.6, 0.045, 0.012]} />
        <meshStandardMaterial color={COLORS.navyLight} emissive={COLORS.navyLight} emissiveIntensity={0.5} />
      </mesh>
    </group>
  );
}

// ─── Meeting Table ────────────────────────────────────────────────────────────

function MeetingTable({ position }: { position: [number, number, number] }) {
  return (
    <group position={position}>
      <mesh position={[0, 0.78, 0]} castShadow receiveShadow>
        <boxGeometry args={[4.0, 0.11, 2.1]} />
        <meshStandardMaterial color={COLORS.walnutDark} roughness={0.4} metalness={0.15} />
      </mesh>
      <mesh position={[0, 0.78, 0]}>
        <boxGeometry args={[4.02, 0.06, 2.12]} />
        <meshStandardMaterial color={COLORS.brassGold} metalness={0.7} roughness={0.4} />
      </mesh>
      {[[-1.7, -0.85], [1.7, -0.85], [-1.7, 0.85], [1.7, 0.85]].map(([x, z], i) => (
        <mesh key={i} position={[x, 0.38, z]}>
          <cylinderGeometry args={[0.06, 0.06, 0.76, 10]} />
          <meshStandardMaterial color={COLORS.darkMetal} metalness={0.75} roughness={0.25} />
        </mesh>
      ))}
      {/* Centerpiece — folder + glasses */}
      <mesh position={[0, 0.84, 0]}>
        <boxGeometry args={[0.6, 0.012, 0.45]} />
        <meshStandardMaterial color="#FFFFFF" roughness={0.85} />
      </mesh>
      {[-1.3, -0.4, 0.4, 1.3].map((x, i) => (
        <mesh key={`g-${i}`} position={[x, 0.86, -0.7]}>
          <cylinderGeometry args={[0.045, 0.04, 0.1, 10]} />
          <meshStandardMaterial color="#DBEAFE" transparent opacity={0.6} roughness={0.1} />
        </mesh>
      ))}
    </group>
  );
}

// ─── Reception Desk ───────────────────────────────────────────────────────────

function ReceptionDesk({ position }: { position: [number, number, number] }) {
  return (
    <group position={position}>
      <mesh position={[0, 0.68, 0]} castShadow receiveShadow>
        <boxGeometry args={[3.4, 1.36, 1.4]} />
        <meshStandardMaterial color={COLORS.walnutMid} roughness={0.5} metalness={0.1} />
      </mesh>
      <mesh position={[0, 0.68, 0.71]}>
        <boxGeometry args={[3.4, 1.36, 0.04]} />
        <meshStandardMaterial color={COLORS.walnutDark} roughness={0.3} metalness={0.2} />
      </mesh>
      <mesh position={[0, 1.38, 0]}>
        <boxGeometry args={[3.4, 0.08, 1.4]} />
        <meshStandardMaterial color={COLORS.walnutLight} roughness={0.3} metalness={0.15} />
      </mesh>
      {/* Trim accent */}
      <mesh position={[0, 1.35, 0.7]}>
        <boxGeometry args={[3.4, 0.04, 0.02]} />
        <meshStandardMaterial color={COLORS.brassGold} metalness={0.85} roughness={0.25} />
      </mesh>
      {/* Monitor */}
      <mesh position={[-0.9, 1.12, 0.1]}>
        <boxGeometry args={[0.7, 0.46, 0.05]} />
        <meshStandardMaterial color="#1F2937" />
      </mesh>
      <mesh position={[-0.9, 1.14, 0.13]}>
        <boxGeometry args={[0.62, 0.38, 0.01]} />
        <meshStandardMaterial color={COLORS.navyLight} emissive={COLORS.navyLight} emissiveIntensity={0.4} />
      </mesh>
    </group>
  );
}

// ─── Mic Stand ────────────────────────────────────────────────────────────────

function MicStand({ position, active }: { position: [number, number, number]; active: boolean }) {
  const ref = useRef<THREE.Mesh>(null);
  useFrame((state) => {
    if (ref.current && active) {
      (ref.current.material as THREE.MeshStandardMaterial).emissiveIntensity =
        0.6 + Math.sin(state.clock.elapsedTime * 5) * 0.4;
    }
  });
  return (
    <group position={position}>
      <mesh position={[0, 0.04, 0]}>
        <cylinderGeometry args={[0.28, 0.28, 0.08, 14]} />
        <meshStandardMaterial color={COLORS.darkMetal} metalness={0.7} roughness={0.25} />
      </mesh>
      <mesh position={[0, 0.7, 0]}>
        <cylinderGeometry args={[0.035, 0.035, 1.3, 8]} />
        <meshStandardMaterial color={COLORS.chromeSilver} metalness={0.85} roughness={0.2} />
      </mesh>
      <mesh ref={ref} position={[0, 1.42, 0]} castShadow>
        <sphereGeometry args={[0.14, 14, 14]} />
        <meshStandardMaterial
          color={active ? "#EF4444" : "#6B7280"}
          emissive={active ? "#EF4444" : "#000"}
          emissiveIntensity={active ? 0.9 : 0}
          roughness={0.35} metalness={0.7}
        />
      </mesh>
      {active && <PulseRing color="#EF4444" />}
    </group>
  );
}

// ─── Glass Divider ────────────────────────────────────────────────────────────

function GlassDivider({ position, color }: { position: [number, number, number]; color: string }) {
  return (
    <group position={position}>
      <mesh castShadow>
        <boxGeometry args={[0.06, 2.4, 13]} />
        <meshStandardMaterial color="#E0F2FE" transparent opacity={0.18} metalness={0.4} roughness={0.05} emissive={color} emissiveIntensity={0.05} />
      </mesh>
      <mesh position={[0, 1.22, 0]}>
        <boxGeometry args={[0.12, 0.1, 13]} />
        <meshStandardMaterial color={COLORS.chromeSilver} metalness={0.9} roughness={0.15} />
      </mesh>
      <mesh position={[0, 0.05, 0]}>
        <boxGeometry args={[0.12, 0.1, 13]} />
        <meshStandardMaterial color={COLORS.chromeSilver} metalness={0.9} roughness={0.15} />
      </mesh>
      {[-5, -2, 1, 4].map((z, i) => (
        <mesh key={i} position={[0, 1.2, z]}>
          <boxGeometry args={[0.07, 2.35, 0.05]} />
          <meshStandardMaterial color={COLORS.chromeSilver} metalness={0.8} roughness={0.2} />
        </mesh>
      ))}
    </group>
  );
}

// ─── Back Wall with bright windows ────────────────────────────────────────────

function BackWall({ x, width, accentColor }: { x: number; width: number; accentColor: string }) {
  const cx = x + width / 2;
  return (
    <group>
      <mesh position={[cx, 1.6, 0.1]} castShadow receiveShadow>
        <boxGeometry args={[width, 3.2, 0.22]} />
        <meshStandardMaterial color={COLORS.wallCream} roughness={0.85} />
      </mesh>
      {/* Wood baseboard */}
      <mesh position={[cx, 0.12, 0.22]}>
        <boxGeometry args={[width, 0.22, 0.05]} />
        <meshStandardMaterial color={COLORS.walnutDark} roughness={0.6} metalness={0.1} />
      </mesh>
      {/* Crown molding */}
      <mesh position={[cx, 3.05, 0.22]}>
        <boxGeometry args={[width, 0.12, 0.05]} />
        <meshStandardMaterial color={COLORS.walnutLight} roughness={0.5} />
      </mesh>
      {/* Window frame */}
      <mesh position={[cx, 1.9, 0.24]}>
        <boxGeometry args={[width * 0.74, 1.8, 0.08]} />
        <meshStandardMaterial color={COLORS.walnutDark} roughness={0.3} metalness={0.3} />
      </mesh>
      {/* Bright window glass (sky) */}
      <mesh position={[cx, 1.9, 0.28]}>
        <boxGeometry args={[width * 0.7, 1.66, 0.02]} />
        <meshStandardMaterial
          color="#BFE3FF"
          emissive="#BFE3FF"
          emissiveIntensity={0.5}
          transparent opacity={0.95}
          roughness={0.05} metalness={0.3}
          toneMapped={false}
        />
      </mesh>
      {/* Cross dividers */}
      <mesh position={[cx, 1.9, 0.3]}>
        <boxGeometry args={[width * 0.7, 0.05, 0.02]} />
        <meshStandardMaterial color={COLORS.walnutDark} metalness={0.4} />
      </mesh>
      <mesh position={[cx, 1.9, 0.3]}>
        <boxGeometry args={[0.05, 1.66, 0.02]} />
        <meshStandardMaterial color={COLORS.walnutDark} metalness={0.4} />
      </mesh>
      {/* Decorative wall accent strip */}
      <mesh position={[cx, 2.85, 0.22]}>
        <boxGeometry args={[width * 0.85, 0.02, 0.03]} />
        <meshStandardMaterial color={accentColor} emissive={accentColor} emissiveIntensity={0.4} />
      </mesh>
    </group>
  );
}

// ─── Room Glow ────────────────────────────────────────────────────────────────

function RoomGlow({ position, color, active, size = [9, 13] }: { position: [number, number, number]; color: string; active: boolean; size?: [number, number] }) {
  const ref = useRef<THREE.Mesh>(null);
  useFrame((state) => {
    if (ref.current && active) {
      (ref.current.material as THREE.MeshBasicMaterial).opacity =
        0.1 + Math.sin(state.clock.elapsedTime * 1.2) * 0.05;
    }
  });
  if (!active) return null;
  return (
    <mesh ref={ref} position={position} rotation={[-Math.PI / 2, 0, 0]}>
      <planeGeometry args={size} />
      <meshBasicMaterial color={color} transparent opacity={0.12} depthWrite={false} />
    </mesh>
  );
}

// ─── Character (BIGGER, more proportional) ───────────────────────────────────

function Character3D({
  position,
  targetPosition,
  suitColor,
  skinColor,
  hairColor,
  shirtColor = "#FFFFFF",
  tieColor,
  label,
  labelColor,
  isWorking = false,
}: {
  position: [number, number, number];
  targetPosition: [number, number, number];
  suitColor: string;
  skinColor: string;
  hairColor: string;
  shirtColor?: string;
  tieColor?: string;
  label: string;
  labelColor: string;
  isWorking?: boolean;
}) {
  const groupRef = useRef<THREE.Group>(null);
  const headRef = useRef<THREE.Group>(null);
  const torsoRef = useRef<THREE.Group>(null);
  const leftArmRef = useRef<THREE.Group>(null);
  const rightArmRef = useRef<THREE.Group>(null);
  const currentPos = useRef(new THREE.Vector3(...position));
  // Each character has a unique seed so they don't move in lockstep
  const seed = useRef(Math.random() * 10);

  useFrame((state, delta) => {
    if (!groupRef.current) return;
    const t = state.clock.elapsedTime + seed.current;

    // Smooth position lerp toward target
    const target = new THREE.Vector3(...targetPosition);
    currentPos.current.lerp(target, Math.min(delta * 2.5, 1));
    groupRef.current.position.copy(currentPos.current);

    // Always-on breathing — vertical bobbing
    groupRef.current.position.y = currentPos.current.y + Math.sin(t * 1.4) * 0.025;

    // Subtle body sway side-to-side
    groupRef.current.rotation.z = Math.sin(t * 0.7) * 0.015;

    // Head: continuous slow look-around
    if (headRef.current) {
      headRef.current.rotation.y = Math.sin(t * 0.5) * 0.35 + Math.sin(t * 1.3) * 0.1;
      headRef.current.rotation.x = Math.sin(t * 0.9) * 0.08 - (isWorking ? 0.15 : 0);
    }

    // Torso: lean forward when working, gentle rotation when idle
    if (torsoRef.current) {
      const targetLean = isWorking ? -0.18 + Math.sin(t * 2.5) * 0.04 : Math.sin(t * 0.6) * 0.02;
      torsoRef.current.rotation.x = THREE.MathUtils.lerp(torsoRef.current.rotation.x, targetLean, delta * 3);
      torsoRef.current.rotation.y = Math.sin(t * 0.4) * 0.04;
    }

    // Arms: typing motion when working, idle sway otherwise
    if (leftArmRef.current && rightArmRef.current) {
      if (isWorking) {
        // Fast typing
        leftArmRef.current.rotation.x  = -0.35 + Math.sin(t * 7.0) * 0.18;
        rightArmRef.current.rotation.x = -0.35 + Math.sin(t * 7.0 + Math.PI) * 0.18;
        leftArmRef.current.rotation.z  = 0.18;
        rightArmRef.current.rotation.z = -0.18;
      } else {
        // Gentle sway / occasional gesture
        leftArmRef.current.rotation.x  = Math.sin(t * 0.9) * 0.12;
        rightArmRef.current.rotation.x = Math.sin(t * 0.9 + 0.5) * 0.12;
        leftArmRef.current.rotation.z  = 0.08 + Math.sin(t * 0.5) * 0.04;
        rightArmRef.current.rotation.z = -0.08 - Math.sin(t * 0.5) * 0.04;
      }
    }
  });

  return (
    <group ref={groupRef} position={position} scale={CHAR_SCALE}>
      {/* Legs (fixed) */}
      <mesh position={[-0.12, 0.32, 0]} castShadow>
        <boxGeometry args={[0.22, 0.64, 0.26]} />
        <meshStandardMaterial color="#1E293B" roughness={0.85} />
      </mesh>
      <mesh position={[0.12, 0.32, 0]} castShadow>
        <boxGeometry args={[0.22, 0.64, 0.26]} />
        <meshStandardMaterial color="#1E293B" roughness={0.85} />
      </mesh>
      {/* Shoes */}
      <mesh position={[-0.12, 0.03, 0.08]}>
        <boxGeometry args={[0.22, 0.08, 0.36]} />
        <meshStandardMaterial color="#1A1A1A" roughness={0.4} metalness={0.1} />
      </mesh>
      <mesh position={[0.12, 0.03, 0.08]}>
        <boxGeometry args={[0.22, 0.08, 0.36]} />
        <meshStandardMaterial color="#1A1A1A" roughness={0.4} metalness={0.1} />
      </mesh>

      {/* ── TORSO (leans when working) — pivot at hip y=0.64 ── */}
      <group ref={torsoRef} position={[0, 0.64, 0]}>
        {/* Suit body */}
        <mesh position={[0, 0.3, 0]} castShadow>
          <boxGeometry args={[0.54, 0.7, 0.36]} />
          <meshStandardMaterial color={suitColor} roughness={0.72} />
        </mesh>
        {/* Shoulders */}
        <mesh position={[0, 0.58, 0]} castShadow>
          <boxGeometry args={[0.58, 0.12, 0.38]} />
          <meshStandardMaterial color={suitColor} roughness={0.75} />
        </mesh>
        {/* Shirt */}
        <mesh position={[0, 0.34, 0.15]}>
          <boxGeometry args={[0.22, 0.6, 0.06]} />
          <meshStandardMaterial color={shirtColor} roughness={0.85} />
        </mesh>
        {/* Tie */}
        {tieColor && (
          <mesh position={[0, 0.31, 0.19]}>
            <boxGeometry args={[0.07, 0.44, 0.02]} />
            <meshStandardMaterial color={tieColor} roughness={0.55} metalness={0.1} />
          </mesh>
        )}
        {/* Tie knot */}
        {tieColor && (
          <mesh position={[0, 0.57, 0.2]}>
            <boxGeometry args={[0.08, 0.07, 0.025]} />
            <meshStandardMaterial color={tieColor} roughness={0.55} />
          </mesh>
        )}

        {/* ── LEFT ARM (pivot at shoulder) ── */}
        <group ref={leftArmRef} position={[-0.38, 0.58, 0]}>
          <mesh position={[0, -0.31, 0]} castShadow>
            <boxGeometry args={[0.2, 0.62, 0.24]} />
            <meshStandardMaterial color={suitColor} roughness={0.72} />
          </mesh>
          {/* Hand */}
          <mesh position={[0, -0.66, 0]}>
            <sphereGeometry args={[0.1, 10, 10]} />
            <meshStandardMaterial color={skinColor} roughness={0.8} />
          </mesh>
        </group>

        {/* ── RIGHT ARM ── */}
        <group ref={rightArmRef} position={[0.38, 0.58, 0]}>
          <mesh position={[0, -0.31, 0]} castShadow>
            <boxGeometry args={[0.2, 0.62, 0.24]} />
            <meshStandardMaterial color={suitColor} roughness={0.72} />
          </mesh>
          <mesh position={[0, -0.66, 0]}>
            <sphereGeometry args={[0.1, 10, 10]} />
            <meshStandardMaterial color={skinColor} roughness={0.8} />
          </mesh>
        </group>

        {/* ── HEAD GROUP (rotates independently) ── */}
        <group ref={headRef} position={[0, 0.78, 0]}>
          {/* Neck */}
          <mesh position={[0, -0.1, 0]}>
            <cylinderGeometry args={[0.085, 0.095, 0.14, 10]} />
            <meshStandardMaterial color={skinColor} roughness={0.8} />
          </mesh>
          {/* Head */}
          <mesh position={[0, 0.13, 0]} castShadow>
            <sphereGeometry args={[0.25, 18, 18]} />
            <meshStandardMaterial color={skinColor} roughness={0.78} />
          </mesh>
          {/* Hair */}
          <mesh position={[0, 0.3, -0.02]}>
            <sphereGeometry args={[0.258, 16, 12, 0, Math.PI * 2, 0, Math.PI * 0.55]} />
            <meshStandardMaterial color={hairColor} roughness={0.95} />
          </mesh>
          {/* Eyes */}
          <mesh position={[-0.08, 0.15, 0.225]}>
            <sphereGeometry args={[0.03, 8, 8]} />
            <meshStandardMaterial color="#0A0A0A" roughness={0.1} />
          </mesh>
          <mesh position={[0.08, 0.15, 0.225]}>
            <sphereGeometry args={[0.03, 8, 8]} />
            <meshStandardMaterial color="#0A0A0A" roughness={0.1} />
          </mesh>
          {/* Eyebrows */}
          <mesh position={[-0.08, 0.23, 0.22]}>
            <boxGeometry args={[0.06, 0.012, 0.01]} />
            <meshStandardMaterial color={hairColor} roughness={1} />
          </mesh>
          <mesh position={[0.08, 0.23, 0.22]}>
            <boxGeometry args={[0.06, 0.012, 0.01]} />
            <meshStandardMaterial color={hairColor} roughness={1} />
          </mesh>
        </group>
      </group>

      {/* BIG label */}
      <Html position={[0, 2.25, 0]} center distanceFactor={14} zIndexRange={[20, 20]}>
        <div style={{
          background: "rgba(255,255,255,0.96)",
          border: `1.5px solid ${labelColor}`,
          borderRadius: "10px",
          padding: "5px 12px",
          color: labelColor,
          fontSize: "14px",
          fontWeight: "900",
          whiteSpace: "nowrap",
          letterSpacing: "0.5px",
          userSelect: "none",
          pointerEvents: "none",
          boxShadow: `0 4px 16px ${labelColor}50, 0 1px 4px rgba(0,0,0,0.12)`,
        }}>
          {label}
        </div>
      </Html>

      {isWorking && <PulseRing color={labelColor} />}
    </group>
  );
}

// ─── Deputy Desk ──────────────────────────────────────────────────────────────

function DeputyDesk({ position, deputyName, departmentName }: {
  position: [number, number, number];
  deputyName?: string;
  departmentName: string;
}) {
  return (
    <group position={position}>
      <Desk position={[0, 0, 0]} accentColor={COLORS.emeraldLight} width={2.4} />
      <Chair position={[0, 0, 1.2]} color="#1F2937" />
      <Plant position={[1.5, 0, -0.2]} />
      <Html position={[0, 2.9, 0]} center distanceFactor={16} zIndexRange={[15, 15]}>
        <div style={{
          background: "rgba(255,255,255,0.96)",
          border: `1.5px solid ${COLORS.emeraldDeep}`,
          borderRadius: "10px",
          padding: "6px 14px",
          color: COLORS.emeraldDeep,
          fontSize: "15px",
          fontWeight: "800",
          whiteSpace: "nowrap",
          textAlign: "center",
          userSelect: "none",
          pointerEvents: "none",
          boxShadow: `0 2px 8px ${COLORS.emeraldDeep}30, 0 1px 3px rgba(0,0,0,0.1)`,
          letterSpacing: "0.2px",
        }}>
          {departmentName}
          {deputyName && (
            <div style={{ fontSize: "12px", color: "#059669", marginTop: 3, fontWeight: 600, letterSpacing: 0 }}>
              {deputyName}
            </div>
          )}
        </div>
      </Html>
    </group>
  );
}

// ─── Flying Document ──────────────────────────────────────────────────────────

function FlyingDoc({ from, to, color }: { from: [number, number, number]; to: [number, number, number]; color: string }) {
  const ref = useRef<THREE.Mesh>(null);
  const t = useRef(0);
  useFrame((_, delta) => {
    t.current = Math.min(1, t.current + delta * 0.32);
    if (ref.current) {
      const p = t.current;
      ref.current.position.x = from[0] + (to[0] - from[0]) * p;
      ref.current.position.z = from[2] + (to[2] - from[2]) * p;
      ref.current.position.y = Math.sin(p * Math.PI) * 5 + 1.5;
      ref.current.rotation.y = p * Math.PI * 3;
      ref.current.rotation.x = Math.sin(p * Math.PI * 2) * 0.3;
    }
  });
  return (
    <mesh ref={ref} castShadow>
      <boxGeometry args={[0.55, 0.015, 0.7]} />
      <meshStandardMaterial color="#FFFFFF" emissive={color} emissiveIntensity={0.3} />
    </mesh>
  );
}

// ─── Leadership layout — 10 desks arranged in 5×2 grid ───────────────────────

const DEPUTY_SLOTS: Array<[number, number, number]> = [
  // Row 1 (front, closer to camera)
  [4,  0, 19],
  [11, 0, 19],
  [18, 0, 19],
  [25, 0, 19],
  [32, 0, 19],
  // Row 2 (back)
  [4,  0, 27],
  [11, 0, 27],
  [18, 0, 27],
  [25, 0, 27],
  [32, 0, 27],
];

/**
 * Shorten long position titles for the desk label.
 * Examples:
 *   "Hokim o'rinbosari - Oila va xotin-qizlar boshqarmasi boshlig'i" → "Hokim o'rinbosari"
 *   "Matbuot kotibi - Maslahatchi" → "Matbuot kotibi"
 *   "Hokimning birinchi o'rinbosari" → "Hokimning birinchi o'rinbosari"
 */
function shortenPosition(p: string): string {
  // Split on common delimiters: " - ", " – ", " — "
  const parts = p.split(/\s+[-–—]\s+/);
  let title = parts[0].trim();
  if (title.length > 30) {
    title = title.slice(0, 28).trimEnd() + "…";
  }
  return title;
}

// ─── Main Office Scene ────────────────────────────────────────────────────────

function OfficeScene({
  stage, deputies, recording, elapsedSeconds, onStart, onStop, onReset, onPdfUpload,
}: {
  stage: OfficeStage;
  deputies: Deputy[];
  recording?: Recording | null;
  elapsedSeconds: number;
  onStart: () => Promise<void>;
  onStop: () => Promise<void>;
  onReset: () => void;
  onPdfUpload?: (file: File) => Promise<void>;
}) {
  // ─── Delivery sequence state machine ───────────────────────────────────────
  // Phases when stage === "done":
  //   0  → Tahlilchi walks from AI room toward Devonxona (corridor)
  //   1  → Tahlilchi arrives at Devonxona desk, hands papers
  //   2..2+N-1 → Devon walks to each task-recipient leader's office
  //   2+N → Devon returns to Devonxona desk
  const [deliveryPhase, setDeliveryPhase] = useState(0);

  // Compute which leadership slots received tasks (deduped, ordered)
  const taskDeputyIndices = useMemo(() => {
    if (!recording?.tasks?.length) return [] as number[];
    const seen = new Set<number>();
    const out: number[] = [];
    for (const t of recording.tasks) {
      // Session tasks carry assignee_id (real member uuid); fall back to legacy deputy.id
      const assigneeId = t.assignee_id ?? t.deputy?.id;
      const slotIdx = deputies.findIndex((d) => String(d.id) === String(assigneeId));
      if (slotIdx >= 0 && slotIdx < DEPUTY_SLOTS.length && !seen.has(slotIdx)) {
        seen.add(slotIdx);
        out.push(slotIdx);
      }
    }
    return out;
  }, [recording, deputies]);

  // Reset on stage change
  useEffect(() => {
    if (stage !== "done") {
      setDeliveryPhase(0);
    }
  }, [stage]);

  // Advance phase
  useEffect(() => {
    if (stage !== "done") return;
    const totalPhases = 2 + taskDeputyIndices.length; // handoff + deliveries + return
    if (deliveryPhase >= totalPhases) return;
    const dwell = deliveryPhase === 0 ? 1800 : deliveryPhase === 1 ? 2200 : 2200;
    const t = setTimeout(() => setDeliveryPhase((p) => p + 1), dwell);
    return () => clearTimeout(t);
  }, [stage, deliveryPhase, taskDeputyIndices.length]);

  // ─── Position overrides during delivery sequence ───────────────────────────
  let tahlilchiTarget: [number, number, number] = AI_POS[stage];
  let devonTarget: [number, number, number] = DEVON_POS[stage];

  if (stage === "done") {
    // Tahlilchi journey: AI room → corridor → Devonxona doorway → wait → return
    if (deliveryPhase === 0)       tahlilchiTarget = [24, 0, 11];  // mid corridor between AI/Devon
    else if (deliveryPhase === 1)  tahlilchiTarget = [28, 0, 5];   // at Devon desk handing over
    else                            tahlilchiTarget = [22, 0, 11];  // return to corridor (rest)

    // Devon clerk:
    //  phases 0-1: at desk waiting / receiving
    //  phase 2..2+N-1: visiting each leader
    //  phase 2+N: return home
    if (deliveryPhase < 2) {
      devonTarget = [29, 0, 5]; // at desk receiving
    } else {
      const visitIdx = deliveryPhase - 2;
      if (visitIdx < taskDeputyIndices.length) {
        const slot = DEPUTY_SLOTS[taskDeputyIndices[visitIdx]];
        // Stand at the front-side of the leader's desk (one tile closer to corridor)
        devonTarget = [slot[0], 0, slot[2] + 1.6];
      } else {
        devonTarget = [29, 0, 5]; // home
      }
    }
  }

  const activeRoom = getActiveRoom(stage);

  const showFlyingDoc1 = stage === "uploading" || stage === "transcribing";
  const showFlyingDoc2 = stage === "summarizing";
  const showFlyingDoc3 = stage === "done";

  const isYWorking = stage === "recording" || stage === "uploading";
  const isKWorking = stage === "transcribing";
  const isAWorking = stage === "summarizing";
  const isDWorking = stage === "done";

  return (
    <>
      {/* ── DAYTIME LIGHTING ── */}
      <ambientLight intensity={2.2} color="#ffffff" />
      <hemisphereLight args={["#cce5ff", "#e8dfcc", 1.6]} />
      <directionalLight
        position={[15, 30, 25]}
        intensity={2.5}
        castShadow
        color="#fff8e7"
        shadow-mapSize={[2048, 2048]}
        shadow-camera-near={1}
        shadow-camera-far={100}
        shadow-camera-left={-40}
        shadow-camera-right={40}
        shadow-camera-top={40}
        shadow-camera-bottom={-40}
      />
      {/* Fill from window side */}
      <directionalLight position={[18, 8, -8]} intensity={1.3} color="#dde8ff" />

      {/* Room accent point lights */}
      <pointLight position={[4.5,  3.2, 6]}  intensity={1.2} color={COLORS.yordamchiCol} distance={12} decay={2} />
      <pointLight position={[13.5, 3.2, 6]}  intensity={1.2} color={COLORS.kotibCol}    distance={12} decay={2} />
      <pointLight position={[22.5, 3.2, 6]}  intensity={1.4} color={COLORS.aiCol}       distance={12} decay={2} />
      <pointLight position={[31.5, 3.2, 6]}  intensity={1.2} color={COLORS.devonCol}    distance={12} decay={2} />

      {/* Ceiling lights as visible fixtures */}
      <CeilingLight position={[4.5,  4.4, 6]}  color="#FFFBEB" intensity={1.2} />
      <CeilingLight position={[13.5, 4.4, 6]}  color="#FFFBEB" intensity={1.2} />
      <CeilingLight position={[22.5, 4.4, 6]}  color="#FFFBEB" intensity={1.2} />
      <CeilingLight position={[31.5, 4.4, 6]}  color="#FFFBEB" intensity={1.2} />
      <CeilingLight position={[9,    4.4, 23]} color="#FFFBEB" intensity={1.0} />
      <CeilingLight position={[27,   4.4, 23]} color="#FFFBEB" intensity={1.0} />

      {/* Light atmospheric fog */}
      <fog attach="fog" args={["#e8f0fa", 75, 140]} />

      {/* ── MARBLE FLOOR ── */}
      <MarbleFloor position={[0, 0, 0]} width={36} depth={13} />
      {/* Corridor (slightly different marble) */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[18, 0.01, 14]} receiveShadow>
        <planeGeometry args={[36, 2.2]} />
        <meshStandardMaterial color={COLORS.marbleDark} roughness={0.2} metalness={0.1} />
      </mesh>
      {/* Gold inlay strip in corridor */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[18, 0.02, 14]}>
        <planeGeometry args={[34, 0.12]} />
        <meshStandardMaterial color={COLORS.brassGold} metalness={0.85} roughness={0.3} />
      </mesh>
      {/* Carpet for leadership wing */}
      <Carpet position={[18, 0.005, 23.5]} width={36} depth={17} color={COLORS.carpetWarm} />

      {/* Room floor glows */}
      <RoomGlow position={[4.5,  0.02, 6]}  color={COLORS.yordamchiCol} active={activeRoom === "yordamchi"} size={[9, 12]} />
      <RoomGlow position={[13.5, 0.02, 6]}  color={COLORS.kotibCol}     active={activeRoom === "kotib"}     size={[9, 12]} />
      <RoomGlow position={[22.5, 0.02, 6]}  color={COLORS.aiCol}        active={activeRoom === "ai"}        size={[9, 12]} />
      <RoomGlow position={[31.5, 0.02, 6]}  color={COLORS.devonCol}     active={activeRoom === "devon"}     size={[9, 12]} />

      {/* Back walls */}
      <BackWall x={0}  width={9} accentColor={COLORS.yordamchiCol} />
      <BackWall x={9}  width={9} accentColor={COLORS.kotibCol} />
      <BackWall x={18} width={9} accentColor={COLORS.aiCol} />
      <BackWall x={27} width={9} accentColor={COLORS.devonCol} />

      {/* Side walls */}
      <mesh position={[-0.12, 1.6, 6.5]} castShadow receiveShadow>
        <boxGeometry args={[0.22, 3.2, 15]} />
        <meshStandardMaterial color={COLORS.wallWarm} roughness={0.85} />
      </mesh>
      <mesh position={[36.12, 1.6, 6.5]} castShadow receiveShadow>
        <boxGeometry args={[0.22, 3.2, 15]} />
        <meshStandardMaterial color={COLORS.wallWarm} roughness={0.85} />
      </mesh>

      {/* Deputies wing walls */}
      <mesh position={[-0.12, 1.6, 23]} castShadow receiveShadow>
        <boxGeometry args={[0.22, 3.2, 18]} />
        <meshStandardMaterial color={COLORS.wallWarm} roughness={0.85} />
      </mesh>
      <mesh position={[36.12, 1.6, 23]} castShadow receiveShadow>
        <boxGeometry args={[0.22, 3.2, 18]} />
        <meshStandardMaterial color={COLORS.wallWarm} roughness={0.85} />
      </mesh>
      <mesh position={[18, 1.6, 32.1]} castShadow receiveShadow>
        <boxGeometry args={[36.4, 3.2, 0.22]} />
        <meshStandardMaterial color={COLORS.wallWarm} roughness={0.85} />
      </mesh>

      {/* Glass dividers */}
      <GlassDivider position={[9,  1.22, 6.5]} color={COLORS.yordamchiCol} />
      <GlassDivider position={[18, 1.22, 6.5]} color={COLORS.kotibCol} />
      <GlassDivider position={[27, 1.22, 6.5]} color={COLORS.aiCol} />

      {/* Room labels — BIG */}
      <RoomLabel position={[4.5,  3.6, 6]} text="YORDAMCHI" color={COLORS.yordamchiCol} />
      <RoomLabel position={[13.5, 3.6, 6]} text="KOTIB"     color={COLORS.kotibCol} />
      <RoomLabel position={[22.5, 3.6, 6]} text="AI TAHLIL" color={COLORS.aiCol} />
      <RoomLabel position={[31.5, 3.6, 6]} text="DEVONXONA" color={COLORS.devonCol} />

      {/* ── YORDAMCHI ROOM ── */}
      <Desk     position={[4,   0,  5]}   accentColor={COLORS.yordamchiCol} width={2.6} />
      <Chair    position={[4,   0,  6.5]} color="#1E293B" />
      <Bookshelf position={[1.3, 0, 0.85]} />
      <MicStand position={[6.0, 0,  3.5]} active={stage === "recording"} />
      <FilingCabinet position={[7.2, 0, 2]} />
      <FilingCabinet position={[8.1, 0, 2]} />
      <Plant    position={[0.7, 0, 10.5]} tall />
      <Whiteboard position={[4.5, 2.3, 0.35]} />

      {/* ── KOTIB ROOM ── */}
      <Desk     position={[11,  0,  5]}   accentColor={COLORS.kotibCol} />
      <Desk     position={[15,  0,  5]}   accentColor={COLORS.kotibCol} rotation={Math.PI} />
      <Chair    position={[11,  0,  6.5]} color="#1E293B" />
      <Chair    position={[15,  0,  3.5]} color="#1E293B" />
      <Bookshelf position={[17.4, 0, 1.2]} />
      <FilingCabinet position={[9.5, 0, 1.5]} />
      <Printer  position={[9.5, 1.42, 2.2]} />
      <Plant    position={[9.5, 0, 10.5]} />
      <Whiteboard position={[13.5, 2.3, 0.35]} />

      {/* ── AI ROOM ── */}
      <ServerRack position={[19, 1.2, 1.2]} />
      <ServerRack position={[21, 1.2, 1.2]} />
      <ServerRack position={[23, 1.2, 1.2]} />
      <Desk     position={[22,  0,  6]}   accentColor={COLORS.aiCol} />
      <Desk     position={[19,  0,  6]}   accentColor={COLORS.aiCol} />
      <Chair    position={[22,  0,  7.5]} color="#1E293B" />
      <Chair    position={[19,  0,  7.5]} color="#1E293B" />
      <Plant    position={[18.5, 0, 10.5]} tall />

      {/* ── DEVONXONA ROOM ── */}
      <Desk     position={[29,   0,  4.5]} accentColor={COLORS.devonCol} />
      <Desk     position={[32.5, 0,  4.5]} accentColor={COLORS.devonCol} />
      <Chair    position={[29,   0,  6.0]} color="#1E293B" />
      <Chair    position={[32.5, 0,  6.0]} color="#1E293B" />
      <MeetingTable position={[31, 0, 9.5]} />
      <Chair    position={[28.5, 0, 9.5]} color="#1E293B" />
      <Chair    position={[30.2, 0, 9.5]} color="#1E293B" />
      <Chair    position={[31.8, 0, 9.5]} color="#1E293B" />
      <Chair    position={[33.5, 0, 9.5]} color="#1E293B" />
      <Bookshelf position={[35.2, 0, 7]} height={2.2} />
      <Plant    position={[35.3, 0, 2]} />
      {/* Document tray */}
      <mesh position={[27.8, 0.78, 4.5]} castShadow>
        <boxGeometry args={[0.65, 0.06, 0.5]} />
        <meshStandardMaterial color={COLORS.walnutDark} roughness={0.5} />
      </mesh>
      <mesh position={[27.8, 0.87, 4.5]}>
        <boxGeometry args={[0.62, 0.03, 0.46]} />
        <meshStandardMaterial color="#FFFFFF" roughness={0.85} />
      </mesh>

      {/* ── CORRIDOR ── */}
      <WaterCooler   position={[10,  0, 14]} />
      <WaterCooler   position={[26,  0, 14]} />
      <Plant         position={[5,   0, 14]} />
      <Plant         position={[14,  0, 14]} />
      <Plant         position={[22,  0, 14]} />
      <Plant         position={[31,  0, 14]} tall />
      <ReceptionDesk position={[18,  0, 14]} />

      {/* ── LEADERSHIP WING — one desk per REAL office member (no placeholders) ── */}
      {deputies.slice(0, DEPUTY_SLOTS.length).map((deputy, i) => (
        <DeputyDesk
          key={deputy.id ?? i}
          position={DEPUTY_SLOTS[i]}
          deputyName={deputy.full_name}
          departmentName={shortenPosition(deputy.position)}
        />
      ))}
      {/* Gold inlay strips between deputy rows */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[18, 0.025, 23.5]}>
        <planeGeometry args={[34, 0.08]} />
        <meshStandardMaterial color={COLORS.brassGold} metalness={0.85} roughness={0.3} />
      </mesh>

      {/* ── LEADERSHIP CUBICLE PARTITIONS (private offices) ───────────────
         Glass walls with walnut trim, separating each desk into its own
         executive office. Heights ~2.6 — modern open-office partition.
      ─────────────────────────────────────────────────────────────────── */}

      {/* Vertical dividers (between adjacent desks, x = 7.5 / 14.5 / 21.5 / 28.5) */}
      {[7.5, 14.5, 21.5, 28.5].map((x) => (
        <group key={`v-${x}`} position={[x, 0, 23.5]}>
          {/* Glass panel */}
          <mesh position={[0, 1.3, 0]} castShadow>
            <boxGeometry args={[0.06, 2.4, 14]} />
            <meshStandardMaterial color="#DCE9F5" transparent opacity={0.25} metalness={0.3} roughness={0.08} />
          </mesh>
          {/* Top walnut trim */}
          <mesh position={[0, 2.55, 0]}>
            <boxGeometry args={[0.12, 0.1, 14]} />
            <meshStandardMaterial color={COLORS.walnutDark} metalness={0.4} roughness={0.4} />
          </mesh>
          {/* Bottom walnut base */}
          <mesh position={[0, 0.18, 0]}>
            <boxGeometry args={[0.12, 0.36, 14]} />
            <meshStandardMaterial color={COLORS.walnutDark} roughness={0.55} />
          </mesh>
          {/* Vertical stiles every 4m */}
          {[-5, -1, 3].map((z, i) => (
            <mesh key={i} position={[0, 1.3, z]}>
              <boxGeometry args={[0.08, 2.45, 0.06]} />
              <meshStandardMaterial color={COLORS.walnutMid} metalness={0.3} roughness={0.4} />
            </mesh>
          ))}
        </group>
      ))}

      {/* Horizontal divider between row 1 and row 2 (z = 23.5) */}
      <group position={[18, 0, 23.5]}>
        <mesh position={[0, 1.3, 0]} castShadow>
          <boxGeometry args={[36, 2.4, 0.06]} />
          <meshStandardMaterial color="#DCE9F5" transparent opacity={0.25} metalness={0.3} roughness={0.08} />
        </mesh>
        <mesh position={[0, 2.55, 0]}>
          <boxGeometry args={[36, 0.1, 0.12]} />
          <meshStandardMaterial color={COLORS.walnutDark} metalness={0.4} roughness={0.4} />
        </mesh>
        <mesh position={[0, 0.18, 0]}>
          <boxGeometry args={[36, 0.36, 0.12]} />
          <meshStandardMaterial color={COLORS.walnutDark} roughness={0.55} />
        </mesh>
      </group>

      {/* Front-of-wing partition (between corridor and row 1, z = 15.5) */}
      <group position={[18, 0, 15.5]}>
        <mesh position={[0, 1.3, 0]} castShadow>
          <boxGeometry args={[36, 2.4, 0.06]} />
          <meshStandardMaterial color="#DCE9F5" transparent opacity={0.22} metalness={0.3} roughness={0.08} />
        </mesh>
        <mesh position={[0, 2.55, 0]}>
          <boxGeometry args={[36, 0.1, 0.12]} />
          <meshStandardMaterial color={COLORS.walnutDark} metalness={0.4} roughness={0.4} />
        </mesh>
        {/* Door gaps — 4 openings centered between cubicles */}
        {[3.75, 11.0, 18.0, 25.0, 32.0].map((x) => (
          <mesh key={`door-${x}`} position={[x - 18, 1.3, 0.06]}>
            <boxGeometry args={[1.6, 2.3, 0.02]} />
            <meshStandardMaterial color="#000" transparent opacity={0} />
          </mesh>
        ))}
      </group>

      {/* Cubicle nameplates (small gold plate above each door) */}
      {DEPUTY_SLOTS.slice(0, 5).map((s, i) => (
        <mesh key={`name-${i}`} position={[s[0], 2.3, 15.55]}>
          <boxGeometry args={[1.0, 0.18, 0.04]} />
          <meshStandardMaterial color={COLORS.brassGold} metalness={0.8} roughness={0.3} emissive={COLORS.brassGold} emissiveIntensity={0.15} />
        </mesh>
      ))}

      {/* Per-cubicle desk lamps glowing emerald accent on the cubicle walls */}
      {DEPUTY_SLOTS.map((s, i) => (
        <pointLight
          key={`cl-${i}`}
          position={[s[0], 2.2, s[2]]}
          intensity={0.6}
          color="#FFEDC2"
          distance={5}
          decay={2}
        />
      ))}

      {/* ── CHARACTERS ── */}
      <Character3D
        position={YORDAMCHI_POS.idle}
        targetPosition={YORDAMCHI_POS[stage]}
        suitColor="#1E3A8A"
        skinColor="#E0B188"
        hairColor="#3D2817"
        tieColor={COLORS.goldAccent}
        label="Yordamchi"
        labelColor={COLORS.yordamchiCol}
        isWorking={isYWorking}
      />
      <Character3D
        position={KOTIB_POS.idle}
        targetPosition={KOTIB_POS[stage]}
        suitColor="#3730A3"
        skinColor="#E5BE9C"
        hairColor="#1A0E05"
        tieColor={COLORS.brassGold}
        label="Kotib"
        labelColor={COLORS.kotibCol}
        isWorking={isKWorking}
      />
      <Character3D
        position={AI_POS.idle}
        targetPosition={tahlilchiTarget}
        suitColor="#581C87"
        skinColor="#D9A878"
        hairColor="#0A0A0A"
        tieColor="#C4B5FD"
        label="Tahlilchi"
        labelColor={COLORS.aiCol}
        isWorking={isAWorking}
      />
      <Character3D
        position={DEVON_POS.idle}
        targetPosition={devonTarget}
        suitColor="#064E3B"
        skinColor="#D8A065"
        hairColor="#2D1B0E"
        tieColor="#5EEAD4"
        label="Devonxona"
        labelColor={COLORS.devonCol}
        isWorking={isDWorking}
      />

      {/* Flying documents — process pipeline */}
      {showFlyingDoc1 && <FlyingDoc from={[4, 1.2, 5]}     to={[13.5, 1.2, 5]}   color={COLORS.yordamchiCol} />}
      {showFlyingDoc2 && <FlyingDoc from={[13.5, 1.2, 5]}  to={[22.5, 1.2, 5]}   color={COLORS.kotibCol} />}

      {/* Phase 0-1: Tahlilchi hands off to Devonxona */}
      {stage === "done" && deliveryPhase <= 1 && (
        <FlyingDoc
          key={`handoff-${deliveryPhase}`}
          from={[22.5, 1.5, 5]}
          to={[28, 1.5, 5]}
          color={COLORS.aiCol}
        />
      )}

      {/* Phase 2..2+N-1: Devonxona clerk delivers to each leader */}
      {stage === "done" &&
        deliveryPhase >= 2 &&
        deliveryPhase < 2 + taskDeputyIndices.length &&
        (() => {
          const slot = DEPUTY_SLOTS[taskDeputyIndices[deliveryPhase - 2]];
          return (
            <>
              <FlyingDoc
                key={`delivery-${deliveryPhase}`}
                from={[29, 1.5, 5]}
                to={[slot[0], 1.5, slot[2]]}
                color={COLORS.devonCol}
              />
              {/* Highlight ring on the receiving leader's desk */}
              <group position={[slot[0], 0.04, slot[2]]}>
                <PulseRing color={COLORS.emeraldDeep} />
              </group>
            </>
          );
        })()}

      {/* Persistent gold check mark above each leader who has received their tasks */}
      {stage === "done" &&
        taskDeputyIndices.slice(0, Math.max(0, deliveryPhase - 1)).map((idx) => {
          const slot = DEPUTY_SLOTS[idx];
          return (
            <Html key={`done-${idx}`} position={[slot[0], 2.7, slot[2]]} center distanceFactor={22} zIndexRange={[14, 14]}>
              <div style={{
                width: 22, height: 22, borderRadius: "50%",
                background: COLORS.emeraldDeep, color: "white",
                display: "flex", alignItems: "center", justifyContent: "center",
                fontSize: 14, fontWeight: 900,
                boxShadow: `0 2px 8px ${COLORS.emeraldDeep}80`,
                pointerEvents: "none",
              }}>
                ✓
              </div>
            </Html>
          );
        })}

      {/* ── IN-WORLD ACTION BUTTONS ─────────────────────────────────────────
        Placed in the empty FRONT floor area of each room (z ≈ 11),
        NOT on the window wall (z ≈ 0–6) where the room labels live.
        Y kept low (~1.4) so they read as floor kiosks, not ceiling tags.
      ─────────────────────────────────────────────────────────────────────── */}

      {/* Yordamchi kiosk pedestal */}
      <mesh position={[3, 0.05, 11]} receiveShadow>
        <cylinderGeometry args={[0.85, 1.0, 0.1, 24]} />
        <meshStandardMaterial color={COLORS.yordamchiCol} roughness={0.45} metalness={0.3} emissive={COLORS.yordamchiCol} emissiveIntensity={0.18} />
      </mesh>
      <mesh position={[3, 0.6, 11]} castShadow>
        <cylinderGeometry args={[0.18, 0.22, 1.1, 16]} />
        <meshStandardMaterial color={COLORS.darkMetal} roughness={0.4} metalness={0.6} />
      </mesh>

      {/* Mic kiosk — Yordamchi room front floor (x: 0–9, z: 10–12 is free) */}
      <Html position={[3, 1.4, 11]} center distanceFactor={11} zIndexRange={[30, 30]}>
        <MicButton
          stage={stage}
          elapsedSeconds={elapsedSeconds}
          onStart={onStart}
          onStop={onStop}
          onReset={onReset}
        />
      </Html>

      {/* Kotib kiosk pedestal — always rendered so the floor doesn't look empty */}
      <mesh position={[14, 0.05, 11]} receiveShadow>
        <cylinderGeometry args={[0.85, 1.0, 0.1, 24]} />
        <meshStandardMaterial color={COLORS.kotibCol} roughness={0.45} metalness={0.3} emissive={COLORS.kotibCol} emissiveIntensity={0.18} />
      </mesh>
      <mesh position={[14, 0.6, 11]} castShadow>
        <cylinderGeometry args={[0.18, 0.22, 1.1, 16]} />
        <meshStandardMaterial color={COLORS.darkMetal} roughness={0.4} metalness={0.6} />
      </mesh>

      {/* PDF kiosk — Kotib room front floor (x: 9–18, z: 10–12 is free) */}
      {onPdfUpload && (stage === "idle" || stage === "done" || stage === "error") && (
        <Html position={[14, 1.4, 11]} center distanceFactor={11} zIndexRange={[30, 30]}>
          <PdfButton onPdfUpload={onPdfUpload} />
        </Html>
      )}
    </>
  );
}

// ─── Shared circular icon button (in-world, anchored above its room) ────────

const ROOM_BTN_BASE: React.CSSProperties = {
  width: 64,
  height: 64,
  borderRadius: "50%",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  cursor: "pointer",
  border: "none",
  transition: "transform 180ms cubic-bezier(.2,.7,.3,1.2), box-shadow 180ms ease, background 180ms ease",
  outlineOffset: 4,
  userSelect: "none",
};

// Small caption pill shown under each room button so an icon-only (sometimes
// white) button is never left without a text label.
const ROOM_BTN_CAPTION: React.CSSProperties = {
  fontSize: 11,
  fontWeight: 700,
  color: "#334155",
  background: "rgba(255,255,255,0.96)",
  padding: "2px 10px",
  borderRadius: 8,
  border: "1px solid rgba(15,23,42,0.08)",
  boxShadow: "0 1px 3px rgba(0,0,0,0.08)",
  whiteSpace: "nowrap",
};

// ─── Mic Button (Yordamchi room — navy blue) ─────────────────────────────────

function MicButton({ stage, elapsedSeconds, onStart, onStop, onReset }: {
  stage: OfficeStage;
  elapsedSeconds: number;
  onStart: () => Promise<void>;
  onStop: () => Promise<void>;
  onReset: () => void;
}) {
  const [loading, setLoading] = useState(false);
  const [hover, setHover] = useState(false);

  const handleStart = async () => { setLoading(true); try { await onStart(); } finally { setLoading(false); } };
  const handleStop  = async () => { setLoading(true); try { await onStop();  } finally { setLoading(false); } };

  // ─ Recording: red pulsing stop button + small time badge below
  if (stage === "recording") {
    return (
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
        <button
          onClick={handleStop}
          disabled={loading}
          aria-label="Yozishni to'xtatish"
          onMouseEnter={() => setHover(true)}
          onMouseLeave={() => setHover(false)}
          style={{
            ...ROOM_BTN_BASE,
            background: "linear-gradient(135deg, #DC2626 0%, #991B1B 100%)",
            boxShadow: hover
              ? "0 0 0 6px rgba(220,38,38,0.18), 0 10px 28px rgba(220,38,38,0.55)"
              : "0 0 0 4px rgba(220,38,38,0.22), 0 8px 22px rgba(220,38,38,0.4)",
            transform: hover ? "scale(1.06)" : "scale(1)",
            color: "white",
            animation: "officePulse 1.2s ease-in-out infinite",
          }}
        >
          {loading ? <Loader2 className="animate-spin" size={28} /> : <StopCircle size={30} strokeWidth={2.2} />}
        </button>
        <span style={{
          fontSize: 11, fontWeight: 800, color: "#DC2626",
          background: "rgba(255,255,255,0.95)",
          padding: "2px 8px", borderRadius: 8,
          fontVariantNumeric: "tabular-nums",
          border: "1px solid rgba(220,38,38,0.3)",
          boxShadow: "0 1px 3px rgba(0,0,0,0.1)",
        }}>
          {formatTime(elapsedSeconds)}
        </span>
        <style>{`@keyframes officePulse { 0%,100% { box-shadow: 0 0 0 4px rgba(220,38,38,0.22), 0 8px 22px rgba(220,38,38,0.4); } 50% { box-shadow: 0 0 0 10px rgba(220,38,38,0.08), 0 10px 28px rgba(220,38,38,0.5); } }`}</style>
      </div>
    );
  }

  // ─ Processing states: dim spinner
  if (stage === "uploading" || stage === "transcribing" || stage === "summarizing") {
    return (
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
        <button
          disabled
          aria-label="Jarayon davom etmoqda"
          style={{
            ...ROOM_BTN_BASE,
            background: "rgba(255,255,255,0.92)",
            color: COLORS.yordamchiCol,
            boxShadow: "0 0 0 3px rgba(30,64,175,0.18), 0 6px 18px rgba(30,64,175,0.25)",
            cursor: "default",
          }}
        >
          <Loader2 className="animate-spin" size={28} />
        </button>
        <span style={ROOM_BTN_CAPTION}>Jarayonda…</span>
      </div>
    );
  }

  // ─ Done / error: reset
  if (stage === "done" || stage === "error") {
    return (
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
        <button
          onClick={onReset}
          aria-label="Qaytadan boshlash"
          onMouseEnter={() => setHover(true)}
          onMouseLeave={() => setHover(false)}
          style={{
            ...ROOM_BTN_BASE,
            background: "rgba(255,255,255,0.95)",
            color: "#475569",
            boxShadow: hover
              ? "0 0 0 5px rgba(100,116,139,0.15), 0 8px 22px rgba(15,23,42,0.18)"
              : "0 0 0 3px rgba(100,116,139,0.1), 0 6px 16px rgba(15,23,42,0.12)",
            transform: hover ? "scale(1.06)" : "scale(1)",
          }}
        >
          <RotateCcw size={26} strokeWidth={2.2} />
        </button>
        <span style={ROOM_BTN_CAPTION}>Qaytadan</span>
      </div>
    );
  }

  // ─ Idle: navy mic button — primary CTA
  return (
    <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 6 }}>
      <button
        onClick={handleStart}
        disabled={loading}
        aria-label="Yozishni boshlash"
        onMouseEnter={() => setHover(true)}
        onMouseLeave={() => setHover(false)}
        style={{
          ...ROOM_BTN_BASE,
          background: hover
            ? "linear-gradient(135deg, #2563EB 0%, #1E40AF 100%)"
            : "linear-gradient(135deg, #1E40AF 0%, #1E3A8A 100%)",
          color: "white",
          boxShadow: hover
            ? "0 0 0 6px rgba(30,64,175,0.18), 0 10px 28px rgba(30,64,175,0.45)"
            : "0 0 0 4px rgba(30,64,175,0.22), 0 6px 20px rgba(30,64,175,0.35)",
          transform: hover ? "scale(1.08)" : "scale(1)",
          animation: "micIdle 2.4s ease-in-out infinite",
        }}
      >
        {loading ? <Loader2 className="animate-spin" size={28} /> : <Mic size={30} strokeWidth={2.2} />}
        <style>{`@keyframes micIdle { 0%,100% { box-shadow: 0 0 0 4px rgba(30,64,175,0.22), 0 6px 20px rgba(30,64,175,0.35); } 50% { box-shadow: 0 0 0 8px rgba(30,64,175,0.1), 0 8px 24px rgba(30,64,175,0.42); } }`}</style>
      </button>
      <span style={ROOM_BTN_CAPTION}>Ovoz buyruq</span>
    </div>
  );
}

// ─── PDF Button (Kotib room — indigo) ────────────────────────────────────────

function PdfButton({ onPdfUpload }: { onPdfUpload: (file: File) => Promise<void> }) {
  const [uploading, setUploading] = useState(false);
  const [hover, setHover] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try { await onPdfUpload(file); } finally { setUploading(false); e.target.value = ""; }
  };

  return (
    <>
      <input ref={inputRef} type="file" accept=".pdf" className="hidden" onChange={handleFile} />
      <button
        onClick={() => inputRef.current?.click()}
        disabled={uploading}
        aria-label="PDF hujjat yuklash"
        onMouseEnter={() => setHover(true)}
        onMouseLeave={() => setHover(false)}
        style={{
          ...ROOM_BTN_BASE,
          background: hover
            ? "linear-gradient(135deg, #6366F1 0%, #4338CA 100%)"
            : "linear-gradient(135deg, #4F46E5 0%, #4338CA 100%)",
          color: "white",
          boxShadow: hover
            ? "0 0 0 6px rgba(79,70,229,0.18), 0 10px 28px rgba(79,70,229,0.45)"
            : "0 0 0 4px rgba(79,70,229,0.2), 0 6px 20px rgba(79,70,229,0.32)",
          transform: hover ? "scale(1.08)" : "scale(1)",
          animation: "pdfIdle 2.4s ease-in-out infinite",
        }}
      >
        {uploading ? <Loader2 className="animate-spin" size={28} /> : <FileText size={28} strokeWidth={2.2} />}
        <style>{`@keyframes pdfIdle { 0%,100% { box-shadow: 0 0 0 4px rgba(79,70,229,0.2), 0 6px 20px rgba(79,70,229,0.32); } 50% { box-shadow: 0 0 0 8px rgba(79,70,229,0.08), 0 8px 24px rgba(79,70,229,0.4); } }`}</style>
      </button>
    </>
  );
}

// ─── Export ───────────────────────────────────────────────────────────────────

export function OfficeCanvas({ stage, elapsedSeconds, deputies, recording, onStart, onStop, onReset, onPdfUpload }: OfficeCanvasProps) {
  return (
    <div className="w-full h-full relative">
      <Canvas
        shadows
        dpr={[1, 2]}
        camera={{ position: [18, 28, 42], fov: 42 }}
        style={{ background: "linear-gradient(180deg, #e0eaf7 0%, #f3ede0 100%)" }}
        gl={{ antialias: true, powerPreference: "high-performance" }}
        onCreated={({ camera }) => { camera.lookAt(18, 0, 16); }}
      >
        <Suspense fallback={null}>
          <OfficeScene
            stage={stage}
            deputies={deputies}
            recording={recording}
            elapsedSeconds={elapsedSeconds}
            onStart={onStart}
            onStop={onStop}
            onReset={onReset}
            onPdfUpload={onPdfUpload}
          />
        </Suspense>
      </Canvas>
    </div>
  );
}
