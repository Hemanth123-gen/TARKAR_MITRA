"use client";
import { useEffect, useRef, useState } from "react";
import Logo from "@/components/shared/Logo";
import { calmMotion, wait } from "@/lib/motion";

const KEY = "tm_opened";

/** Opening animation: the voice becomes the logo, then flies to its place in the header. Once per visit; a click skips it. */
export default function Splash() {
  const [stage, setStage] = useState<"wait" | "go" | "bye" | "gone">("wait");
  const box = useRef<HTMLDivElement>(null);
  const leave = useRef<() => void>(() => {});

  useEffect(() => {
    let on = true, leaving = false;
    let opened = calmMotion();
    try {
      opened ||= window.sessionStorage.getItem(KEY) === "1";
      window.sessionStorage.setItem(KEY, "1");
    } catch {
      /* storage blocked: show it */
    }
    leave.current = async () => {
      if (leaving) return;
      leaving = true;
      const from = box.current?.querySelector(".mk"), to = document.querySelector(".hd .logo .mk");
      setStage("bye");
      if (from && to) {
        const a = from.getBoundingClientRect(), b = to.getBoundingClientRect();
        const x = b.x + b.width / 2 - a.x - a.width / 2, y = b.y + b.height / 2 - a.y - a.height / 2;
        from.animate([{ transform: "none" }, { transform: `translate(${x}px,${y}px) scale(${b.width / a.width})` }],
          { duration: 620, easing: "cubic-bezier(.6,0,.2,1)", fill: "forwards" });
      }
      await wait(600);
      if (on) setStage("gone");
    };
    void (async () => {
      if (opened) {
        await wait(0);
        if (on) setStage("gone");
        return;
      }
      await Promise.race([document.fonts.ready, wait(900)]);
      if (on) setStage("go");
      await wait(3100);
      if (on) leave.current();
    })();
    return () => { on = false; };
  }, []);

  if (stage === "gone") return null;
  return (
    <div ref={box} className={`splash ${stage === "wait" ? "" : stage === "go" ? "go" : "go bye"}`} aria-hidden="true" onClick={() => leave.current()}>
      <div className="sl0"><Logo /><span className="nm"><b lang="mr">तक्रार मित्र</b><b lang="en">Takrar Mitra</b></span></div>
    </div>
  );
}
