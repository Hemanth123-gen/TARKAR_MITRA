"use client";
import { useEffect, useRef, type CSSProperties } from "react";
import Phone from "@/components/home/PhoneScreens";
import Icon from "@/components/site/Icon";
import { momentClass, usePinned } from "@/hooks/usePinned";
import { PROBLEMS } from "@/lib/problems";
import { useSite } from "@/lib/site-text";

const COLORS = [["#6a3fb0", "#ede4f8"], PROBLEMS.water.color, PROBLEMS.garbage.color, PROBLEMS.light.color, PROBLEMS.safe.color];

/** Scrolling changes the words on the left and both phones on the right together. */
export default function FiveMoments() {
  const { s } = useSite();
  const { section, stage, moment } = usePinned<HTMLDivElement>(5);
  const phones = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = phones.current;
    if (!el) return;
    const ro = new ResizeObserver(() => el.style.setProperty("--k", String(Math.min(1.15, (el.clientHeight - 20) / 626, el.clientWidth / 500))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return (
    <section className="feats" id="app" ref={section}>
      <div className="stage" ref={stage} style={{ "--c": COLORS[moment][0], "--ct": COLORS[moment][1] } as CSSProperties}>
        <div className="w">
          <div className="tx">
            <h2>{s("ah")}</h2>
            <div className="stk">
              {([1, 2, 3, 4, 5] as const).map((i) => (
                <article key={i} className={momentClass(i - 1, moment)}>
                  <h3>{s(`a${i}`)}</h3><p>{s(`a${i}p`)}</p>
                  <ul>{s(`a${i}l`).split("|").map((x) => <li key={x}><Icon name="ok" /><span>{x}</span></li>)}</ul>
                </article>
              ))}
            </div>
            <div className="dots" aria-hidden="true">{COLORS.map((c, i) => <i key={c[0]} className={i <= moment ? "on" : ""} />)}</div>
          </div>
          <div className="phs" ref={phones} aria-hidden="true" inert>
            <Phone place="back" moment={(moment + 1) % 5} />
            <Phone place="front" moment={moment} />
          </div>
        </div>
      </div>
    </section>
  );
}
