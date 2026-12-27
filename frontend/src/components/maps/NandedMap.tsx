"use client";
import { useEffect, useMemo, useRef, useState, type CSSProperties, type PointerEvent, type ReactNode } from "react";
import { boxOf, inside, labelPoint, MAP_CREDIT, pathOf, px, py, useMapData, type Box, type MapData } from "@/components/maps/geo";

export interface Pin { id: string; lat: number; lng: number; text: string; name: string; color: string; ink: string; approx?: boolean; onClick?(): void }
interface View { s: number; tx: number; ty: number }
interface Label { key: string; x: number; y: number; w: number; h: number }

const fit = (b: Box, w: number, h: number, pad: number): View => {
  const s = Math.min((w - pad * 2) / (b.x1 - b.x0), (h - pad * 2) / (b.y1 - b.y0));
  return { s, tx: w / 2 - (s * (b.x0 + b.x1)) / 2, ty: h / 2 - (s * (b.y0 + b.y1)) / 2 };
};
const overlaps = (a: Label, b: Label) => Math.abs(a.x - b.x) * 2 < a.w + b.w && Math.abs(a.y - b.y) * 2 < a.h + b.h;

/**
 * District map drawn as SVG (no map server, no outside request). Press a taluka or zoom in to open it.
 * tone "officer": pins on a quiet map. tone "admin": shaded talukas with a number each.
 */
export default function NandedMap({ tone, label, fill, value, pins = [], route = false, selected, onSelect, canSelect, legend, resetText }: {
  tone: "officer" | "admin"; label: string; fill(t: string): string; value?(t: string): string | number;
  pins?: Pin[]; route?: boolean; selected: string | null; onSelect(t: string | null): void; canSelect?(t: string): boolean;
  legend?: ReactNode; resetText: string;
}) {
  const { data, failed } = useMapData();
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setSize({ w: el.clientWidth, h: el.clientHeight }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return (
    <div ref={box} className={`nmap nmap-${tone}`} role="group" aria-label={label}>
      {failed && <p className="p-4 font-semibold">The map could not be loaded. The list has the same information.</p>}
      {data && size.w > 0 && (
        <Drawing key={selected ?? "all"} {...{ data, size, tone, fill, value, pins, route, selected, onSelect, canSelect, resetText }} />
      )}
      {legend && <div className="nmap-legend">{legend}</div>}
      <p className="nmap-credit">{MAP_CREDIT}</p>
    </div>
  );
}

function Drawing({ data, size, tone, fill, value, pins, route, selected, onSelect, canSelect, resetText }: {
  data: MapData; size: { w: number; h: number }; tone: "officer" | "admin"; fill(t: string): string; value?(t: string): string | number;
  pins: Pin[]; route: boolean; selected: string | null; onSelect(t: string | null): void; canSelect?(t: string): boolean; resetText: string;
}) {
  const shapes = useMemo(() => ({
    mh: Object.entries(data.mh).filter(([n]) => n !== "Nanded").map(([n, r]) => [n, pathOf(r)] as const),
    tal: Object.entries(data.tal).map(([n, r]) => ({ n, d: pathOf(r), p: labelPoint(n, r), rings: r })),
    rivers: pathOf(data.rivers.map((r) => r[1]), false),
    big: pathOf(data.roads.filter((r) => r[0] < 2).map((r) => r[1]), false),
    small: pathOf(data.roads.filter((r) => r[0] === 2).map((r) => r[1]), false),
    rail: pathOf(data.rail.map((r) => r[1]), false),
    all: boxOf(Object.values(data.tal).flat()),
  }), [data]);
  const home = useMemo(() => fit(shapes.all, size.w, size.h, 28), [shapes, size]);
  const start = useMemo(() => (selected ? fit(boxOf(data.tal[selected]), size.w, size.h, tone === "admin" ? 90 : 44) : home),
    [selected, data, size, home, tone]);
  const [moved, setMoved] = useState<View | null>(null);
  const [dragging, setDragging] = useState(false);
  const drag = useRef<{ x: number; y: number; v: View; far: boolean } | null>(null);
  const v = moved ?? start;

  function zoom(f: number) {
    const s = Math.min(Math.max(v.s * f, home.s * 0.8), home.s * 14);
    const [cx, cy] = [(size.w / 2 - v.tx) / v.s, (size.h / 2 - v.ty) / v.s];
    if (selected && s < home.s * 1.25) { onSelect(null); return; }
    if (!selected && s > home.s * 2) {
      const t = shapes.tal.find((x) => inside(cx, cy, x.rings));
      if (t && (!canSelect || canSelect(t.n))) { onSelect(t.n); return; }
    }
    setMoved({ s, tx: size.w / 2 - s * cx, ty: size.h / 2 - s * cy });
  }
  function down(e: PointerEvent) {
    if (e.pointerType === "mouse" && e.button === 0) drag.current = { x: e.clientX, y: e.clientY, v, far: false };
  }
  function move(e: PointerEvent) {
    const d = drag.current;
    if (!d) return;
    const [dx, dy] = [e.clientX - d.x, e.clientY - d.y];
    if (!d.far && Math.hypot(dx, dy) < 5) return;
    d.far = true;
    setDragging(true);
    setMoved({ s: d.v.s, tx: d.v.tx + dx, ty: d.v.ty + dy });
  }
  function up() {
    const far = drag.current?.far;
    drag.current = far ? drag.current : null;
    setDragging(false);
    if (far) setTimeout(() => { drag.current = null; }, 0); // the click after a drag must not select
  }
  const pick = (t: string) => { if (!drag.current?.far && (!canSelect || canSelect(t))) onSelect(t); };
  const at = (x: number, y: number): CSSProperties => ({ left: v.tx + v.s * x, top: v.ty + v.s * y });

  // Names are left out only where they would sit on a pin or on another name.
  const small = size.w < 560;
  const used: Label[] = pins.map((p) => ({ key: p.id, x: v.tx + v.s * px(p.lng), y: v.ty + v.s * py(p.lat) - 22, w: 32, h: 42 }));
  const free = (l: Label) => {
    if (used.some((u) => u.key !== l.key && overlaps(u, l))) return false;
    used.push({ ...l, key: `${l.key}-name` });
    return true;
  };
  const pinNames = new Set(pins.filter((p) => free({
    key: p.id, x: v.tx + v.s * px(p.lng), y: v.ty + v.s * py(p.lat) + 13, w: p.name.length * 7.4 + 4, h: 17,
  })).map((p) => p.id));
  const numbers = value ? shapes.tal.map((t) => {
    const [x, y] = [v.tx + v.s * t.p[0], v.ty + v.s * t.p[1]];
    used.push({ key: t.n, x, y: y - 8, w: 24, h: 20 });
    return { ...t, x, y };
  }) : [];
  const names = new Set(numbers.filter((t) => free({ key: t.n, x: t.x, y: t.y + 11, w: t.n.length * (small ? 6.4 : 7.4), h: 14 })).map((t) => t.n));
  const villages: { n: string; x: number; y: number }[] = [];
  if (selected && tone === "officer") {
    for (const p of data.places.filter((q) => q[5] === selected).sort((a, b) => a[4] - b[4])) {
      if (villages.length >= (small ? 14 : 38)) break;
      const [x, y] = [v.tx + v.s * px(p[3]), v.ty + v.s * py(p[2])];
      const w = p[0].length * 7 + 16;
      if (x < 8 || y < 12 || x + w > size.w - 8 || y > size.h - 40) continue;
      if (free({ key: `v-${p[0]}`, x: x + w / 2, y, w: w + 8, h: 22 })) villages.push({ n: p[0], x: px(p[3]), y: py(p[2]) });
    }
  }
  const order = selected ? [...shapes.tal.filter((t) => t.n !== selected), ...shapes.tal.filter((t) => t.n === selected)] : shapes.tal;

  return (
    <div className={`nmap-stage${dragging ? " drag" : ""}`} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerLeave={up}>
      <svg width={size.w} height={size.h} aria-hidden="true">
        <g style={{ transform: `translate(${v.tx}px,${v.ty}px) scale(${v.s})` }}>
          {shapes.mh.map(([n, d]) => <path key={n} d={d} className="nm-out" />)}
          {order.map((t) => (
            <path key={t.n} d={t.d} className={`nm-tal${selected === t.n ? " on" : ""}${!canSelect || canSelect(t.n) ? " can" : ""}`}
                  style={{ fill: fill(t.n) }} onClick={() => pick(t.n)} />
          ))}
          {tone === "officer" && (
            <g className="nm-lines">
              <path d={shapes.rivers} className="nm-river" />
              {selected && <><path d={shapes.small} className="nm-road3" /><path d={shapes.big} className="nm-road1" /><path d={shapes.big} className="nm-road2" /><path d={shapes.rail} className="nm-rail" /></>}
              {route && pins.length > 1 && <path className="nm-route" d={`M${pins.map((p) => `${px(p.lng)} ${py(p.lat)}`).join("L")}`} />}
            </g>
          )}
        </g>
      </svg>
      {villages.map((p) => <span key={`${p.n}${p.x}`} className="nm-village" style={at(p.x, p.y)}>{p.n}</span>)}
      {numbers.map((t) => (
        <button key={t.n} type="button" className="nm-num" style={{ ...at(t.p[0], t.p[1]), color: value && isDark(fill(t.n)) ? "#fff" : "#1f171c" }}
                aria-label={`${t.n}: ${value?.(t.n)}`} aria-pressed={selected === t.n} onClick={() => pick(t.n)}>
          <b>{value?.(t.n)}</b><span style={{ visibility: names.has(t.n) ? "visible" : "hidden" }}>{t.n}</span>
        </button>
      ))}
      {pins.map((p) => {
        const body = <b>{p.text}</b>;
        const style = { ...at(px(p.lng), py(p.lat)), "--pin": p.color, color: p.ink } as CSSProperties;
        return (
          <span key={p.id}>
            {p.onClick
              ? <button type="button" className={`nm-pin${p.approx ? " approx" : ""}`} style={style} onClick={p.onClick} aria-label={`${p.name}: ${p.text}`}>{body}</button>
              : <span className={`nm-pin${p.approx ? " approx" : ""}`} style={style} aria-hidden="true">{body}</span>}
            {pinNames.has(p.id) && <span className="nm-name" style={at(px(p.lng), py(p.lat))}>{p.name}</span>}
          </span>
        );
      })}
      {selected && <button type="button" className="nm-reset" onClick={() => onSelect(null)}>{resetText}</button>}
      <div className="nm-zoom">
        <button type="button" aria-label="Zoom in" onClick={() => zoom(1.6)}>+</button>
        <button type="button" aria-label="Zoom out" onClick={() => zoom(1 / 1.6)}>−</button>
      </div>
    </div>
  );
}

function isDark(hex: string): boolean {
  const n = parseInt(hex.slice(1), 16);
  return ((n >> 16) * 299 + ((n >> 8) & 255) * 587 + (n & 255) * 114) / 1000 < 140;
}
