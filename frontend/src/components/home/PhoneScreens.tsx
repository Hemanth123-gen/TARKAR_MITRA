import type { ReactNode } from "react";
import ComplaintCard, { type CardData } from "@/components/citizen/ComplaintCard";
import Icon from "@/components/site/Icon";
import OfficerPhoto from "@/components/site/OfficerPhoto";
import Logo from "@/components/shared/Logo";
import { momentClass } from "@/hooks/usePinned";
import { placeName } from "@/lib/home-text";
import { useSite, type SiteKey } from "@/lib/site-text";
import { formatDate } from "@/utils/format";

/** Our own citizen screens with an example complaint, for the phones on the landing page. */
export default function Phone({ place, moment }: { place: "front" | "back"; moment: number }) {
  const { lang, s } = useSite();
  const town = (n: string) => placeName(lang, n);
  const date = (d: string) => formatDate(d, lang, false).replace(/,? ?20\d\d/, "");
  const card = (id: string, problem: SiteKey, dept: SiteKey, category: string, where: string, step: CardData["step"], due: string, closed = false): CardData =>
    ({ id, title: s(problem), line: `${id} · ${town(where)} · ${s(dept)}`, category, step, due: date(due), closed });
  const water = (step: CardData["step"]) => card("GRV-01047", "p_water", "D2", "Water Supply", "Biloli", step, "2026-12-29");

  const top = (
    <>
      <div className="sb">
        <span>9:41</span>
        <svg viewBox="0 0 44 12"><path d="M1 11V8M5 11V6M9 11V3M13 11V1" stroke="currentColor" strokeWidth="2" /><rect x="23" y="1.5" width="17" height="9" rx="2.5" fill="none" stroke="currentColor" /><rect x="25" y="3.5" width="11" height="5" rx="1" fill="currentColor" /></svg>
      </div>
      <div className="mh"><span className="logo"><Logo /><span>{s("name")}</span></span><Icon name="globe" /><Icon name="menu" /></div>
    </>
  );
  const officer = (i: number, says: string) => (
    <>
      <OfficerPhoto mode="speak" loop={says} awake={i === moment} />
      <div className="say"><p className="stt speak"><i /><span>{s("sSpeak")}</span></p><h4>{says}</h4></div>
    </>
  );
  const letter = (text: string, problem: SiteKey, where: string, since: SiteKey, dept: SiteKey, days: number, hidden = false) => (
    <div className="letter">
      <header><h2>{s("dT")}</h2><span className="x">{s("cancel")}</span></header>
      <p className="wd">{text}</p>
      <div className="fd"><small>{s("kP")}</small><b>{s(problem)}</b></div>
      <div className="fd"><small>{s("kL")}</small><b>{town(where)}</b></div>
      <div className="fd"><small>{s("kS")}</small><b>{s(since)}</b></div>
      <div className="two">
        <div className="fd"><small>{s("kD")}</small><b>{s(dept)}</b></div>
        <div className="fd"><small>{s("kT")}</small><b>{days} {s(days > 1 ? "days" : "day")}</b></div>
      </div>
      {hidden && <p className="hid"><Icon name="lock" />{s("hid")}</p>}
      <span className="bt"><Icon name="ok" />{s("conf")}</span>
    </div>
  );
  const tabs = (list: [SiteKey, number][], on: number) => (
    <div className="tabs">{list.map(([k, n], i) => <button key={k} type="button" tabIndex={-1} aria-pressed={i === on}>{s(k)}<span>{n}</span></button>)}</div>
  );
  const pages: ReactNode[] = [
    <div className="sc0" key="talk">
      {officer(0, s("o1"))}
      <div className="act"><span className="bt big"><Icon name="mic" /><span>{s("stop")}</span></span><span className="ib"><Icon name="snd" /></span></div>
    </div>,
    <div key="letter">{letter(s("s_you"), "p_water", "Biloli", "y", "D2", 2)}</div>,
    <div className="mn" key="list">
      <h2>{s("nMine")}</h2>{tabs([["tA", 3], ["tO", 2], ["tC", 1]], 0)}
      <ul className="cs">
        <ComplaintCard s={s} c={water(3)} />
        <ComplaintCard s={s} c={card("GRV-01032", "p_road", "D1", "Roads and Infrastructure", "Nanded", 2, "2026-12-30")} />
        <ComplaintCard s={s} c={card("GRV-00987", "p_garbage", "D3", "Sanitation and Waste", "Nanded", 5, "2026-12-12", true)} />
      </ul>
    </div>,
    <div className="mn" key="fixed">
      <h2>{s("nMine")}</h2>{tabs([["tA", 3], ["tY", 1]], 1)}
      <ul className="cs">
        <ComplaintCard s={s} c={water(4)}>
          <div className="q"><b>{s("isf")}</b><span className="bt">{s("yes")}</span><span className="bt gh">{s("no")}</span></div>
        </ComplaintCard>
      </ul>
      <div className="say"><p className="stt"><i /><span>{s("off")}</span></p><h4>{s("fix")}</h4></div>
    </div>,
    <div className="sc0 sm" key="private">{officer(4, s("oSen"))}{letter(s("e3"), "p_safe", "Nanded", "td", "D17", 1, true)}</div>,
  ];
  return (
    <div className={`ph ${place}`}>
      <div className="sc">
        {pages.map((p, i) => <div key={i} className={`pg ${momentClass(i, moment)}`}><div className="ap">{top}{p}</div></div>)}
      </div>
    </div>
  );
}
