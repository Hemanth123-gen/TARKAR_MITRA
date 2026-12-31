"use client";
import { useEffect, useRef, useState } from "react";
import { momentClass, usePinned } from "@/hooks/usePinned";
import { calmMotion } from "@/lib/motion";
import { PaperHeap, type Scene, type Tag } from "@/lib/paper-heap";
import { useSite } from "@/lib/site-text";

// CPGRAMS monthly report on States, June 2026. In moments 1-3 one paper is 50 complaints, in moment 4 it is 50 people.
export const REPORT = "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/jul/doc2026729936201.pdf";
const OLD = "#b52f4c", NEW = "#a78bd6";
type Label = "pieA" | "pieB" | "s0" | "s1" | "s2" | "s3" | "s4" | "f0" | "f1" | "f2";
const SCENES: Scene<Label>[] = [
  { background: "#f1eaf9", groups: [{ papers: 585, color: NEW }] },
  { background: "#f9edf1", groups: [{ papers: 509, color: OLD, label: "pieA", value: 25453 }, { papers: 76, color: NEW, label: "pieB", value: 3794 }] },
  { background: "#f3eefa", groups: [
    { papers: 509, color: OLD, label: "s0", value: 25453 }, { papers: 214, color: NEW, label: "s1", value: 10698 },
    { papers: 189, color: NEW, label: "s2", value: 9464 }, { papers: 187, color: NEW, label: "s3", value: 9350 },
    { papers: 182, color: NEW, label: "s4", value: 9107 }] },
  { background: "#fbf3ea", groups: [
    { papers: 362, color: OLD, label: "f0", value: 18113 }, { papers: 90, color: "#d18a2c", label: "f1", value: 4498 },
    { papers: 210, color: "#4a9468", label: "f2", value: 10481 }] },
];

export default function ProblemHeap() {
  const { s } = useSite();
  const { section, stage, moment } = usePinned<HTMLDivElement>(4);
  const canvas = useRef<HTMLCanvasElement>(null);
  const heap = useRef<PaperHeap<Label> | null>(null);
  const [tags, setTags] = useState<Tag<Label>[]>([]);

  useEffect(() => {
    if (!canvas.current) return;
    const h = new PaperHeap(canvas.current, SCENES, calmMotion(), setTags);
    heap.current = h;
    const ro = new ResizeObserver(() => h.resize());
    ro.observe(canvas.current);
    return () => {
      ro.disconnect();
      h.dispose();
    };
  }, []);
  useEffect(() => heap.current?.show(moment), [moment]);

  const texts = [["q1", null], ["q2", "q2p"], ["q3", "q3p"], ["q4", "q4p"]] as const; // q1: the number speaks for itself
  return (
    <section className="heap" id="problem" ref={section}>
      <div className="hs" ref={stage} style={{ backgroundColor: SCENES[moment].background }}
           onPointerMove={(e) => {
             const r = e.currentTarget.getBoundingClientRect();
             heap.current?.point(e.clientX - r.left, e.clientY - r.top);
           }}
           onPointerLeave={() => heap.current?.point(-999, -999)}>
        <canvas ref={canvas} aria-hidden="true" />
        <div className="gls" aria-hidden="true" key={moment}>
          {tags.flatMap((g) => [
            <div key={g.label} style={{ left: g.x, top: g.top, width: g.width }}><b style={{ color: g.color }}>{g.value}</b></div>,
            <div key={`${g.label}-name`} className="un" style={{ left: g.x, top: g.bottom, width: g.width }}><span>{s(g.label)}</span></div>,
          ])}
        </div>
        <div className="w">
          <div className="tx">
            <div className="stk">
              {texts.map(([title, text], i) => {
                const Title = i ? "h2" : "h1";
                return <article key={title} className={momentClass(i, moment)}><Title>{s(title)}</Title>{text && <p>{s(text)}</p>}</article>;
              })}
            </div>
            <div className="dots" aria-hidden="true">{texts.map(([k], i) => <i key={k} className={i <= moment ? "on" : ""} />)}</div>
            <p className="note"><b>{s(moment === 3 ? "pq" : "pp")}</b><a href={REPORT} target="_blank" rel="noopener">{s("srcS")}</a></p>
          </div>
        </div>
      </div>
    </section>
  );
}
