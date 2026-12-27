"use client";
const TONES = {
  white: "bg-white text-ink", red: "bg-[#d8432f] text-white", yellow: "bg-saffron-500 text-ink", brand: "bg-brand-600 text-white", wine: "bg-[#a11d57] text-white",
};
export type Tone = keyof typeof TONES;

/** One big number. With onClick it works as a filter button. */
export default function Tile({ value, label, tone, on, onClick }: { value: number | string; label: string; tone: Tone; on?: boolean; onClick?(): void }) {
  const cls = `block rounded-3xl p-4 text-left sm:p-5 ${TONES[tone]}`;
  const body = <><b className="block text-4xl font-semibold sm:text-5xl">{value}</b><span className="mt-1 block font-semibold">{label}</span></>;
  return onClick
    ? <button type="button" aria-pressed={on} onClick={onClick} className={`${cls} cursor-pointer ${on ? "ring-4 ring-ink ring-offset-2" : ""}`}>{body}</button>
    : <div className={cls}>{body}</div>;
}
