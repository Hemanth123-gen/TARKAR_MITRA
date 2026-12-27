"use client";
import { useEffect, useRef } from "react";
import OfficerDrawing from "@/components/site/OfficerDrawing";
import { calmMotion } from "@/lib/motion";
import { OfficerFace } from "@/lib/officer-face";
import { voiceRays, type OfficerMode } from "@/lib/voice-rays";

export interface Speech {
  text: string;
  /** Length of the audio clip, so the lips end together with the voice. */
  seconds: number;
}

/** The officer in a photo frame. The lips move only while `speech` plays (or in a loop for pictures of the app). */
export default function OfficerPhoto({ mode = "", speech = null, loop, frame = true, awake = true }: {
  mode?: OfficerMode; speech?: Speech | null; loop?: string; frame?: boolean; awake?: boolean;
}) {
  const box = useRef<HTMLDivElement>(null);
  const drawing = useRef<SVGSVGElement>(null);
  const rays = useRef<SVGSVGElement>(null);
  const now = useRef({ mode, speech, loop, start: 0 });

  useEffect(() => {
    now.current = { mode, speech, loop, start: speech === now.current.speech ? now.current.start : performance.now() };
  }, [mode, speech, loop]);

  useEffect(() => {
    if (!box.current || !drawing.current || !awake) return;
    const face = new OfficerFace(drawing.current);
    const drawRays = rays.current ? voiceRays(rays.current) : null;
    if (calmMotion()) {
      drawRays?.(1, 0, "");
      return;
    }
    let last = performance.now(), time = 0, raf = 0;
    const tick = (at: number) => {
      raf = requestAnimationFrame(tick);
      const dt = Math.max(0, Math.min(0.05, (at - last) / 1000));
      last = at;
      time += dt;
      const { speech: talk, loop: again, start } = now.current;
      const text = again ?? talk?.text ?? "";
      const seconds = again ? again.length * 0.075 : talk?.seconds ?? 0;
      const done = again ? time % (seconds + 3.2) : (at - start) / 1000;
      face.talking = text !== "" && done >= 0 && done < seconds;
      if (face.talking) face.say(text[Math.floor((done / seconds) * text.length)] ?? " ");
      else face.rest();
      face.step(dt);
      drawRays?.(dt, face.mouth.open, again ? (face.talking ? "speak" : "listen") : now.current.mode);
    };
    // Draw only while the officer is on the screen.
    const io = new IntersectionObserver(([e]) => {
      cancelAnimationFrame(raf);
      if (e.isIntersecting) raf = requestAnimationFrame(tick);
    });
    io.observe(box.current);
    return () => {
      io.disconnect();
      cancelAnimationFrame(raf);
    };
  }, [awake]);

  if (!frame) return <div ref={box} className="pic"><OfficerDrawing svg={drawing} /></div>;
  return (
    <div ref={box} className={`fr ${mode}`}>
      <svg ref={rays} className="rays" viewBox="0 0 520 600" aria-hidden="true" focusable="false" />
      <div className="photo"><OfficerDrawing svg={drawing} /></div>
    </div>
  );
}
