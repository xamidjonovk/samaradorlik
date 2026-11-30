// Typed three.js resource cache for the vendored office scene (no @ts-nocheck —
// pure TS, type-checks clean; only OfficeCanvas3D.tsx needs the JSX exemption).
//
// R3F creates a brand-new BufferGeometry + Material for every `<mesh>` JSX
// element. The office scene has hundreds of identical primitives (floor tiles,
// chair legs, books, partitions…), so that is hundreds of redundant GPU
// allocations. These caches let hot/repeated meshes share one geometry and one
// material instance via `geometry={geo(...)}` / `material={mat(...)}`.
//
// Keys are derived from the constructor args so identical primitives collapse to
// a single cached object. Never mutate a cached material/geometry per-frame —
// animated meshes must keep their own inline material.
import * as THREE from "three";

const geoCache = new Map<string, THREE.BufferGeometry>();
const matCache = new Map<string, THREE.Material>();

export function boxGeo(w: number, h: number, d: number): THREE.BoxGeometry {
  const k = `box:${w},${h},${d}`;
  let g = geoCache.get(k);
  if (!g) { g = new THREE.BoxGeometry(w, h, d); geoCache.set(k, g); }
  return g as THREE.BoxGeometry;
}

export function cylGeo(rt: number, rb: number, h: number, seg: number): THREE.CylinderGeometry {
  const k = `cyl:${rt},${rb},${h},${seg}`;
  let g = geoCache.get(k);
  if (!g) { g = new THREE.CylinderGeometry(rt, rb, h, seg); geoCache.set(k, g); }
  return g as THREE.CylinderGeometry;
}

export function planeGeo(w: number, h: number): THREE.PlaneGeometry {
  const k = `plane:${w},${h}`;
  let g = geoCache.get(k);
  if (!g) { g = new THREE.PlaneGeometry(w, h); geoCache.set(k, g); }
  return g as THREE.PlaneGeometry;
}

interface StdParams {
  color?: string;
  roughness?: number;
  metalness?: number;
  emissive?: string;
  emissiveIntensity?: number;
  transparent?: boolean;
  opacity?: number;
  toneMapped?: boolean;
  side?: THREE.Side;
}

/** Shared MeshStandardMaterial keyed by its visual params. Use only for static
 *  meshes — animated emissive/opacity meshes must keep an inline material. */
export function mat(p: StdParams): THREE.MeshStandardMaterial {
  const k = `std:${p.color ?? ""},${p.roughness ?? ""},${p.metalness ?? ""},${p.emissive ?? ""},${p.emissiveIntensity ?? ""},${p.transparent ?? ""},${p.opacity ?? ""},${p.toneMapped ?? ""},${p.side ?? ""}`;
  let m = matCache.get(k) as THREE.MeshStandardMaterial | undefined;
  if (!m) {
    m = new THREE.MeshStandardMaterial({
      color: p.color,
      roughness: p.roughness,
      metalness: p.metalness,
      emissive: p.emissive,
      emissiveIntensity: p.emissiveIntensity,
      transparent: p.transparent,
      opacity: p.opacity,
      toneMapped: p.toneMapped,
      side: p.side,
    });
    matCache.set(k, m);
  }
  return m;
}
