"use client";
import { useEffect, useRef, useState } from "react";
import { MAP_CREDIT, MAP_URL, type MapData } from "@/components/maps/geo";
import Icon from "@/components/site/Icon";
import { useI18n } from "@/hooks/useI18n";
import { homeText, placeName } from "@/lib/home-text";
import type { Lang } from "@/lib/i18n";
import { calmMotion } from "@/lib/motion";
import { useSite } from "@/lib/site-text";
import type { Story } from "@/story/story3d";

// One complaint as a 3D film. Story time runs from 0 to 8; a caption starts at each number.
const CAPTIONS: [number, string, string][] = [
  [0, "At the hand pump", "Sunita is filling her bucket. Suddenly the water turns yellow. She stops and takes out her phone."],
  [0.45, "You speak", "Say it in your own words"], [1.4, "AI understands", "Your voice becomes a clear complaint"],
  [2.45, "Rules decide", "It goes to the right office"], [3.55, "Time is watched", "Every hour is counted"],
  [4.5, "Repair", "The team repairs the pipe"], [5.75, "You confirm", "Only you can close it"],
  [7.12, "Nanded district", "From one hand pump to the whole district"],
];
// Example colours for the last scene only. Real numbers are on the staff pages.
const EXAMPLE: [string, number, number, number][] = [
  ["Bhokar", 77.67, 19.22, 6], ["Biloli", 77.73, 18.77, 5], ["Hadgaon", 77.66, 19.49, 4], ["Himayatnagar", 77.87, 19.42, 4],
  ["Kandhar", 77.2, 18.87, 3], ["Kinwat", 78.2, 19.62, 3], ["Mahur", 77.92, 19.85, 3], ["Mudkhed", 77.5, 19.16, 3],
  ["Mukhed", 77.37, 18.7, 3], ["Naigaon", 77.58, 18.83, 3], ["Nanded", 77.32, 19.15, 3],
];
function words(lang: Lang) {
  const w = homeText(lang);
  const rows: [string, string][] = [[w("Problem"), w("Water quality")], [w("Place"), w("Biloli Town")], [w("Since"), w("Yesterday")]];
  return {
    say: lang === "hi" ? "कल से पीला पानी आ रहा है" : "कालपासून पिवळे पाणी येत आहे", listening: w("Listening"),
    ask: w("Is the water clear now?"), yes: w("Yes, it is fixed"), no: w("No, not yet"), closed: w("Closed"), dept: w("Water Supply"), rows,
  };
}

/** Plays by itself while at least half of it is on the screen, and waits when the visitor scrolls away. */
export default function StoryScreen() {
  const { s } = useSite();
  const { lang } = useI18n();
  const w = homeText(lang);
  const screen = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const story = useRef<Story | null>(null);
  const time = useRef(0);
  const langRef = useRef(lang);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const [seen, setSeen] = useState(false);
  const [paused, setPaused] = useState(false);
  const [caption, setCaption] = useState(0);

  useEffect(() => {
    langRef.current = lang;
    story.current?.lang();
  }, [lang]);

  useEffect(() => {
    const box = screen.current, cv = canvas.current;
    if (!box || !cv) return;
    let gone = false, asked = false;
    async function load() {
      const json = (u: string) => fetch(u).then((r) => (r.ok ? r.json() : Promise.reject(new Error(u))));
      const [three, woman, geo] = await Promise.all([
        import("@/story/story3d"), json("/story/woman.json") as Promise<unknown>, json(MAP_URL) as Promise<MapData>,
      ]);
      if (gone || !cv) return;
      const st = three.start(cv, {
        calm: calmMotion(), woman, geo, ground: "/story/ground.jpg", spots: EXAMPLE, place: (n) => placeName(langRef.current, n),
        lang: () => langRef.current, text: () => words(langRef.current), frame: () => {},
      });
      story.current = st;
      st.jump(time.current);
      await st.ready;
      if (!gone) setReady(true);
    }
    // Get the 3D files only when the visitor comes near, and never on a "save data" connection (the picture stays).
    const near = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting || asked) return;
      asked = true;
      const net = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
      if (net?.saveData) setFailed(true);
      else load().catch(() => { if (!gone) setFailed(true); });
    }, { rootMargin: "900px 0px" });
    near.observe(box);
    const half = new IntersectionObserver(([e]) => setSeen(e.intersectionRatio >= 0.5), { threshold: [0, 0.5] });
    half.observe(box);
    const start = setTimeout(() => { if (calmMotion()) setPaused(true); }, 0); // reduced motion: only on request
    return () => {
      gone = true;
      clearTimeout(start);
      near.disconnect();
      half.disconnect();
      story.current?.dispose();
      story.current = null;
    };
  }, []);

  const playing = ready && seen && !paused;
  useEffect(() => {
    if (!playing) return;
    story.current?.on();
    let raf = 0, last = performance.now();
    const tick = (at: number) => {
      raf = requestAnimationFrame(tick);
      const dt = Math.max(0, Math.min(0.05, (at - last) / 1000)); // a hidden browser tab does not jump ahead
      last = at;
      time.current += dt * (time.current < 0.45 ? 0.09 : 0.2);
      if (time.current > 9) time.current = 0;
      const now = Math.min(8, time.current);
      story.current?.set(now);
      setCaption(CAPTIONS.filter(([from]) => now >= from).length - 1);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      story.current?.off();
    };
  }, [playing]);

  const [, small, big] = CAPTIONS[caption];
  return (
    <section className="cinema" id="story">
      <div className="w"><h2>{s("mh")}</h2></div>
      <div ref={screen} className={`screen${ready ? " rdy" : ""}`} style={{ backgroundImage: "url(/story/poster.jpg)" }}>
        <canvas ref={canvas} role="img" aria-label={s("mh")} />
        <div className="cc"><small>{w(small)}</small><b>{w(big)}</b></div>
        {caption === CAPTIONS.length - 1 && <p className="cr2">{MAP_CREDIT}</p>}
        {!failed && (
          <button className="pz" type="button" aria-label={s(paused ? "play" : "pause")} onClick={() => setPaused(!paused)}>
            <Icon name={paused ? "play" : "pause"} />
          </button>
        )}
      </div>
    </section>
  );
}
