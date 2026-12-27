"use client";
import Link from "next/link";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { MAP_URL, type MapData } from "@/components/maps/geo";
import { useI18n } from "@/hooks/useI18n";
import { homeText, placeName } from "@/lib/home-text";
import type { Lang } from "@/lib/i18n";
import type { Story } from "@/story/story3d";

// One complaint told while scrolling. `s` is the story time (0 to 8); a caption starts at each CUT.
const CUT = [0.45, 1.4, 2.45, 3.55, 4.5, 5.75, 7.12];
const AT = [0, 1.1, 2.3, 3.2, 4.36, 5.62, 6.82];
const MAP = [[0, 0], [0.045, 0.14], [0.11, 0.34], [0.135, 0.45], [0.23, 1.42], [0.72, 7], [1, 8]];
// Example colours for the last scene only. Real numbers are on the staff pages.
const EXAMPLE: [string, number, number, number][] = [
  ["Bhokar", 77.67, 19.22, 6], ["Biloli", 77.73, 18.77, 5], ["Hadgaon", 77.66, 19.49, 4], ["Himayatnagar", 77.87, 19.42, 4],
  ["Kandhar", 77.2, 18.87, 3], ["Kinwat", 78.2, 19.62, 3], ["Mahur", 77.92, 19.85, 3], ["Mudkhed", 77.5, 19.16, 3],
  ["Mukhed", 77.37, 18.7, 3], ["Naigaon", 77.58, 18.83, 3], ["Nanded", 77.32, 19.15, 3],
];
function lerp(v: number, a: 0 | 1, b: 0 | 1) {
  let i = 1;
  while (i < MAP.length - 1 && v > MAP[i][a]) i += 1;
  const [p, q] = [MAP[i - 1], MAP[i]];
  return p[b] + ((q[b] - p[b]) * (v - p[a])) / (q[a] - p[a]);
}
const stageOf = (s: number) => (s > 0.2 && s < CUT[0] ? 0.5 : CUT.filter((c) => s >= c).length); // 0.5 = the water turns yellow
const hoursOf = (u: number) => Math.round(Math.min(0.8, Math.max(0, u)) * 48);

function words(lang: Lang) {
  const w = homeText(lang);
  const rows: [string, string][] = [
    [w("Problem"), w("Water quality")], [w("Place"), w("Biloli Town")], [w("Since"), w("Yesterday")],
  ];
  return {
    say: lang === "hi" ? "कल से पीला पानी आ रहा है" : "कालपासून पिवळे पाणी येत आहे", listening: w("Listening"),
    ask: w("Is the water clear now?"), yes: w("Yes, it is fixed"), no: w("No, not yet"), closed: w("Closed"), dept: w("Water Supply"), rows,
  };
}

export default function HomeStory() {
  const { lang } = useI18n();
  const w = homeText(lang);
  const run = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const story = useRef<Story | null>(null);
  const langRef = useRef(lang);
  const [stage, setStage] = useState(0);
  const [hours, setHours] = useState(0);
  const [drawn, setDrawn] = useState(false);

  useEffect(() => {
    langRef.current = lang;
    story.current?.lang();
  }, [lang]);

  useEffect(() => {
    const box = run.current;
    const cv = canvas.current;
    if (!box || !cv) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const saveData = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData === true;
    let ended = false;
    const bars = [...box.querySelectorAll<HTMLElement>("[data-bar]")];
    const show = (s: number, u: number) => {
      setStage(stageOf(s));
      setHours(hoursOf(u));
      bars.forEach((b, i) => {
        const a = i ? CUT[i - 1] : 0;
        b.style.transform = `scaleX(${Math.min(1, Math.max(0, (s - a) / (CUT[i] - a)))})`;
      });
    };
    const time = () => {
      const r = box.getBoundingClientRect();
      const s = lerp(Math.min(1, Math.max(0, -r.top / Math.max(1, r.height - window.innerHeight))), 0, 1);
      if (!calm) return s;
      const n = CUT.filter((c) => s >= c).length; // reduced motion: still pictures, one per caption
      return n >= 7 ? 8 : n === 0 && s > 0.2 ? 0.4 : AT[n];
    };
    const onScroll = () => {
      const s = time();
      if (story.current) story.current.set(s);
      else show(s, ((s - 3.8) / 0.62) * 0.8);
    };
    // Draw only while the story is on the screen (saves battery on the rest of the page).
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) story.current?.on(); else story.current?.off(); });

    async function load() {
      const json = (u: string) => fetch(u).then((r) => (r.ok ? r.json() : Promise.reject(new Error(u))));
      const [three, woman, geo] = await Promise.all([
        import("@/story/story3d"), json("/story/woman.json") as Promise<unknown>, json(MAP_URL) as Promise<MapData>,
      ]);
      if (ended || !cv) return;
      const st = three.start(cv, {
        calm, woman, geo, ground: "/story/ground.jpg", spots: EXAMPLE, place: (n) => placeName(langRef.current, n),
        lang: () => langRef.current, text: () => words(langRef.current), frame: (s, _p, i) => show(s, i.u),
      });
      story.current = st;
      st.jump(time());
      io.observe(cv);
      await st.ready;
      if (!ended) setDrawn(true);
    }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    // Slow or limited internet, or no WebGL: the first picture stays and the captions still tell the story.
    if (!saveData) load().catch(() => { story.current?.dispose(); story.current = null; });
    return () => {
      ended = true;
      window.removeEventListener("scroll", onScroll);
      io.disconnect();
      story.current?.dispose();
      story.current = null;
    };
  }, []);

  function go(i: number) {
    const box = run.current;
    if (!box) return;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: box.offsetTop + lerp(AT[i], 1, 0) * (box.offsetHeight - window.innerHeight), behavior: calm ? "instant" : "smooth" });
  }
  const cap = (n: number, kicker: string, title: string, text: string, more?: ReactNode) => (
    <div key={n} className={`cap${stage === n ? " on" : stage > n ? " up" : ""}`} data-c={n} aria-hidden={stage !== n}>
      <p className="font-semibold text-brand-600">{kicker}</p>
      <h2>{title}</h2>
      <p className="text-muted">{text}</p>
      {more}
    </div>
  );
  const late = hours >= 36;
  const steps = [w("Problem"), w("Speak"), w("Understand"), w("Send"), w("Time"), w("Repair"), w("Confirm")];
  return (
    <section ref={run} className="story-run" aria-label={w("How it works")}>
      <div className="story-view">
        {/* eslint-disable-next-line @next/next/no-img-element -- static first picture, shown before the 3D scene */}
        <img src="/story/first.jpg" alt="" className="story-first" fetchPriority="high" />
        <canvas ref={canvas} aria-hidden="true" className={drawn ? "in" : ""} />
        <div className="story-caps">
          <div className={`cap${stage === 0 ? " on" : " up"}`} data-c="0" aria-hidden={stage !== 0}>
            <h1>{w("Speak once")}<br />{w("See it fixed")}</h1>
            <p className="text-lg text-muted">{w("Report water, road, light or safety problems in Nanded district. Use Marathi, Hindi or English, or mix them.")}</p>
            <div className="flex flex-wrap items-center gap-3">
              <Link href="/chat" className="btn-primary text-lg">{w("Speak a complaint")}</Link>
              <span className="text-sm text-muted">{w("No account needed")}</span>
            </div>
            <p className="text-sm font-semibold text-muted">↓ {w("Scroll to follow one complaint")}</p>
          </div>
          {cap(0.5, w("At the hand pump"), w("The water is not clear"), w("Sunita is filling her bucket. Suddenly the water turns yellow. She stops and takes out her phone."))}
          {cap(1, w("You speak"), w("Say it in your own words"), w("Yellow water has been coming since yesterday. Say it once, in the language you use at home."))}
          {cap(2, w("AI understands"), w("Your voice becomes a clear complaint"), w("AI finds the problem, the place and the day. You check it before it is sent."))}
          {cap(3, w("Rules decide"), w("It goes to the right office"), w("Fixed rules choose the department and the deadline. AI does not decide this."))}
          {cap(4, w("Time is watched"), w("Every hour is counted"), w("At 75% of the time, the officer gets a warning. If it is late, the admin is told."), (
            <div className="space-y-2">
              <p className="flex justify-between font-semibold"><span>{w("Time used")}</span><span>{hours} / 48 {w("hours")}</span></p>
              <div className="h-2 overflow-hidden rounded bg-gray-200"><div className={`h-2 origin-left ${late ? "bg-saffron-500" : "bg-[#0b6e6a]"}`} style={{ transform: `scaleX(${hours / 48})` }} /></div>
              <p className={`text-sm font-semibold ${late ? "text-saffron-700" : "text-[#0b6e6a]"}`}>{late ? w("The officer has been warned") : w("The officer is working on it")}</p>
            </div>
          ))}
          {cap(5, w("Repair"), w("The team repairs the pipe"), w("A broken pipe was making the pump water dirty. The complaint is still open."))}
          {cap(6, w("You confirm"), w("Only you can close it"), w("If the water is clear, press yes. If not, the complaint opens again."))}
          {cap(7, w("Nanded district"), w("From one hand pump to the whole district"), w("This is Maharashtra. We start in Nanded. The colours on this map are an example."))}
        </div>
        <nav className="story-bar" aria-label={w("How it works")}>
          <ol>
            {steps.map((x, i) => (
              <li key={x}>
                <button type="button" onClick={() => go(i)} aria-label={x} aria-current={Math.floor(stage) === i ? "step" : undefined}>
                  <i><b data-bar /></i><span>{x}</span>
                </button>
              </li>
            ))}
          </ol>
          <a href="#about">{w("Skip to all information")}</a>
        </nav>
      </div>
    </section>
  );
}
