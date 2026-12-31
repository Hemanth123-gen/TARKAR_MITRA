"use client";
import { useSyncExternalStore } from "react";

// Map of Nanded district. Boundaries: geoBoundaries; places, roads, rivers, rail: OpenStreetMap (both ODbL).
type Line = [number, number][]; // [longitude, latitude]
export interface MapData {
  mh: Record<string, Line[]>; // the 36 districts of Maharashtra
  tal: Record<string, Line[]>; // the 16 talukas of Nanded
  places: [string, string, number, number, number, string][]; // name, -, lat, lng, size rank, taluka
  rivers: [number, Line][];
  roads: [number, Line][];
  rail: [number, Line][];
}
export const MAP_CREDIT = "© OpenStreetMap contributors, geoBoundaries (ODbL)";
export const MAP_URL = "/geo/nanded.json";

let data: MapData | null = null;
let failed = false;
let started = false;
const listeners = new Set<() => void>();
function subscribe(l: () => void) {
  listeners.add(l);
  if (!started) {
    started = true;
    fetch(MAP_URL).then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((d: MapData) => { data = d; })
      .catch(() => { failed = true; started = false; })
      .finally(() => listeners.forEach((x) => x()));
  }
  return () => { listeners.delete(l); };
}
export function useMapData(): { data: MapData | null; failed: boolean } {
  const d = useSyncExternalStore(subscribe, () => data, () => null);
  const f = useSyncExternalStore(subscribe, () => failed && !data, () => false);
  return { data: d, failed: f };
}

const COS = Math.cos((19.15 * Math.PI) / 180);
export const px = (lng: number) => (lng - 77) * 1000 * COS;
export const py = (lat: number) => (20 - lat) * 1000;
export const pathOf = (rings: Line[], close = true) =>
  rings.map((r) => `M${r.map(([x, y]) => `${px(x).toFixed(1)} ${py(y).toFixed(1)}`).join("L")}${close ? "Z" : ""}`).join("");

export interface Box { x0: number; y0: number; x1: number; y1: number }
export function boxOf(lines: Line[]): Box {
  const xs = lines.flat().map((p) => px(p[0]));
  const ys = lines.flat().map((p) => py(p[1]));
  return { x0: Math.min(...xs), y0: Math.min(...ys), x1: Math.max(...xs), y1: Math.max(...ys) };
}

/** Is this map point inside the taluka? (even-odd rule) */
export function inside(x: number, y: number, rings: Line[]): boolean {
  let hit = false;
  for (const r of rings) {
    for (let i = 0, j = r.length - 1; i < r.length; j = i, i += 1) {
      const [ax, ay, bx, by] = [px(r[j][0]), py(r[j][1]), px(r[i][0]), py(r[i][1])];
      if (ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax) hit = !hit;
    }
  }
  return hit;
}

// Label positions where the middle of the shape is not a good place for the name (latitude, longitude).
const LABEL: Record<string, [number, number]> = {
  Kinwat: [19.47, 78.17], Degloor: [18.47, 77.57], Mudkhed: [19.12, 77.52], Nanded: [19.13, 77.27], Himayatnagar: [19.4, 77.86],
};
export function labelPoint(name: string, rings: Line[]): [number, number] {
  const fixed = LABEL[name];
  if (fixed) return [px(fixed[1]), py(fixed[0])];
  const r = rings.reduce((a, b) => (b.length > a.length ? b : a));
  let area = 0, x = 0, y = 0;
  for (let i = 0, j = r.length - 1; i < r.length; j = i, i += 1) {
    const k = r[j][0] * r[i][1] - r[i][0] * r[j][1];
    area += k;
    x += (r[j][0] + r[i][0]) * k;
    y += (r[j][1] + r[i][1]) * k;
  }
  return [px(x / 3 / area), py(y / 3 / area)];
}

/** Position of a village. ok=false: only the taluka or a similar name is known, so it is shown as approximate. */
export function findPlace(d: MapData, taluka: string, locality: string | null | undefined, town: [number, number], i: number) {
  const n = (locality ?? "").trim().toLowerCase();
  if (n && (n === taluka.toLowerCase() || n === `${taluka.toLowerCase()} town`)) return { lat: town[0], lng: town[1], ok: true };
  const here = d.places.filter((p) => p[5] === taluka);
  const exact = n ? here.find((p) => p[0].toLowerCase() === n) : undefined;
  if (exact) return { lat: exact[2], lng: exact[3], ok: true };
  const near = n ? here.find((p) => p[0].toLowerCase().startsWith(`${n} `)) : undefined;
  if (near) return { lat: near[2], lng: near[3], ok: false };
  return { lat: town[0] + 0.035 * Math.sin(i * 2.4 + 0.8), lng: town[1] + 0.035 * Math.cos(i * 2.4 + 0.8), ok: false };
}

// Taluka towns (same values as backend/app/core/talukas.py CENTRES).
export const TOWNS: Record<string, [number, number]> = {
  Ardhapur: [19.28, 77.38], Bhokar: [19.22, 77.67], Biloli: [18.77, 77.73], Degloor: [18.55, 77.58],
  Dharmabad: [18.9, 77.85], Hadgaon: [19.49, 77.66], Himayatnagar: [19.42, 77.87], Kandhar: [18.87, 77.2],
  Kinwat: [19.62, 78.2], Loha: [18.96, 77.13], Mahur: [19.85, 77.92], Mudkhed: [19.16, 77.5], Mukhed: [18.7, 77.37],
  Naigaon: [18.83, 77.58], Nanded: [19.15, 77.32], Umri: [19.04, 77.65],
};
