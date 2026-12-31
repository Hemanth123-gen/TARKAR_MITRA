import type { ReactNode } from "react";
import Icon from "@/components/site/Icon";
import { lookOf } from "@/lib/problems";
import type { SiteText } from "@/lib/site-text";

export interface CardData {
  id: string;
  title: string;
  /** Second line, e.g. number, place, department. */
  line: string;
  category: string | null;
  step: 1 | 2 | 3 | 4 | 5;
  closed: boolean;
  due: string | null;
  fresh?: boolean;
}
const STEPS = [1, 2, 3, 4, 5] as const;

/** One complaint: what it is, how far it is, and when to expect it. Also shown in the phones on the landing page. */
export default function ComplaintCard({ c, s, children }: { c: CardData; s: SiteText; children?: ReactNode }) {
  const { color, icon } = lookOf(c.category);
  return (
    <li className={c.fresh ? "fresh" : ""}>
      <span className="ci" style={{ color: color[0], background: color[1] }}><Icon name={icon} /></span>
      <div className="ct2"><b>{c.title}</b><span>{c.line}</span></div>
      <ol className="tr" aria-label={s("prog")}>
        {STEPS.map((i) => (
          <li key={i} className={`${i <= c.step ? "d" : ""}${i === c.step && !c.closed ? " n" : ""}`} aria-current={i === c.step ? "step" : undefined}>
            <i />{s(`st${i}`)}
          </li>
        ))}
      </ol>
      <p className="du">{c.closed ? s("tC") : c.due && <>{s("by")}<b>{c.due}</b><small>{s("demoDl")}</small></>}</p>
      {children}
    </li>
  );
}
