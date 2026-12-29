"use client";
import type { CSSProperties } from "react";

/** Light cards: white background, the colour only on the left edge and the number. */
const TONES = { white: "#2b4a4b", red: "#c0392b", yellow: "#b7791f", brand: "var(--color-brand-600)", wine: "#a11d57" };
export type Tone = keyof typeof TONES;

/** One big number. With onClick it works as a filter button. */
export default function Tile({ value, label, tone, on, onClick }: { value: number | string; label: string; tone: Tone; on?: boolean; onClick?(): void }) {
  const style = { "--k": TONES[tone] } as CSSProperties;
  const body = <><b>{value}</b><span>{label}</span></>;
  return onClick
    ? <button type="button" aria-pressed={on} onClick={onClick} className="kpi" style={style}>{body}</button>
    : <div className="kpi" style={style}>{body}</div>;
}
