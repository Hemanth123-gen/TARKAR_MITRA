"use client";
import { useEffect, useRef, useState } from "react";

/** A tall section with a stage that stays on the screen; the scroll position chooses one of `count` moments. */
export function usePinned<S extends HTMLElement>(count: number) {
  const section = useRef<HTMLElement>(null);
  const stage = useRef<S>(null);
  const [moment, setMoment] = useState(0);
  useEffect(() => {
    const read = () => {
      if (!section.current || !stage.current) return;
      const box = section.current.getBoundingClientRect();
      const gone = (stage.current.getBoundingClientRect().top - box.top) / (box.height - stage.current.offsetHeight + 1);
      setMoment(Math.max(0, Math.min(count - 1, Math.floor(gone * count))));
    };
    read();
    window.addEventListener("scroll", read, { passive: true });
    window.addEventListener("resize", read);
    return () => {
      window.removeEventListener("scroll", read);
      window.removeEventListener("resize", read);
    };
  }, [count]);
  return { section, stage, moment };
}
/** Class of moment i while moment `now` is shown. */
export const momentClass = (i: number, now: number) => (i === now ? "on" : i < now ? "up" : "");
