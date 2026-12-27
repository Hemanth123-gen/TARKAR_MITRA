"use client";
/* eslint-disable @next/next/no-img-element -- small static pictures, already the right size */
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import Icon from "@/components/site/Icon";
import { calmMotion } from "@/lib/motion";
import { chooseProblem, PROBLEM_KEYS, PROBLEMS, type Problem } from "@/lib/problems";
import { useSite, type SiteKey } from "@/lib/site-text";

// Photos from Wikimedia Commons must name their author. Water and light are pictures from our own 3D scene.
const CREDIT: Partial<Record<Problem, [string, string]>> = {
  road: ["KEmel49, CC BY-SA 4.0", "https://commons.wikimedia.org/wiki/File:Potholes_on_road.jpg"],
  garbage: ["melgupta, CC BY-SA 2.0", "https://commons.wikimedia.org/wiki/File:Garbage_Disposal_Hyderabad_2005.jpg"],
  safe: ["Basargimahesh, CC BY-SA 4.0", "https://commons.wikimedia.org/wiki/File:Karad_Bus_Stand.jpg"],
};

/** The four places a complaint passes: today it gets stuck there, with Takrar Mitra it moves on. */
function Path({ problem, better }: { problem: Problem; better: boolean }) {
  const { s } = useSite();
  const list = useRef<HTMLOListElement>(null);
  const [shown, setShown] = useState(0);
  useEffect(() => {
    const el = list.current;
    if (!el) return;
    const timers: number[] = [];
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      const step = calmMotion() ? 0 : better ? 260 : 620;
      for (let i = 0; i < 4; i++) timers.push(window.setTimeout(() => setShown(i + 1), 250 + i * step));
    }, { threshold: 0.35 });
    io.observe(el);
    return () => {
      io.disconnect();
      timers.forEach(clearTimeout);
    };
  }, [better]);
  const { days, dept } = PROBLEMS[problem];
  return (
    <ol ref={list} className={`pth ${better ? "good" : "bad"}`}>
      {([1, 2, 3, 4] as const).map((i) => (
        <li key={i} className={i <= shown ? "in" : ""}>
          <em><Icon name={better ? "ok" : "cross"} /></em>
          <div>
            <h3>
              {s(`w${i}`)}
              {better && i === 2 && <span className="chip">{s(dept)}</span>}
              {better && i === 3 && <span className="chip">{days} {s(days > 1 ? "days" : "day")}</span>}
            </h3>
            <p>{s(`w${i}${better ? "b" : "a"}`)}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}

export default function ProblemRoute() {
  const { s } = useSite();
  const [problem, setProblem] = useState<Problem>("water");
  const [better, setBetter] = useState(false);
  const credit = CREDIT[problem];
  const name = (k: Problem) => s(`p_${k}` satisfies SiteKey);
  return (
    <section className="route" id="why">
      <div className="w">
        <div className="rl">
          <div className="shot">
            {PROBLEM_KEYS.map((k) => <img key={k} src={`/story/${k}.jpg`} alt={k === problem ? name(k) : ""} loading="lazy" className={k === problem ? "on" : ""} />)}
            <div className="bc"><b>{name(problem)}</b><span>{s(`e_${problem}`)}</span></div>
            {credit ? <a className="cr" href={credit[1]} target="_blank" rel="noopener">{s("pho")}: {credit[0]}</a> : <span className="cr">{s("own3")}</span>}
          </div>
          <div className="th" role="group" aria-label={s("yp")}>
            {PROBLEM_KEYS.map((k) => (
              <button key={k} type="button" aria-pressed={k === problem} onClick={() => setProblem(k)}>
                <img src={`/story/${k}.jpg`} alt="" loading="lazy" /><span>{name(k)}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="rr">
          <h2>{s("yh")}</h2>
          <p className="lead">{s("yp")}</p>
          <div className="sw" role="group" aria-label={s("yh")}>
            <button type="button" data-m="0" aria-pressed={!better} onClick={() => setBetter(false)}>{s("old")}</button>
            <button type="button" data-m="1" aria-pressed={better} onClick={() => setBetter(true)}>{s("now")}</button>
          </div>
          <Path key={`${problem}-${better}`} problem={problem} better={better} />
          <div className="end">
            <Link className="bt" href="/chat" onClick={() => chooseProblem(problem)}><Icon name="mic" /><span>{s("raise")}</span></Link>
            <p className="note">{s("wn")}</p>
          </div>
        </div>
      </div>
    </section>
  );
}
