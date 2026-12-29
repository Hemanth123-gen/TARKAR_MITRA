import type { ReactNode } from "react";

const SHAPES = {
  mic: <><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></>,
  cross: <path d="M6 6l12 12M18 6L6 18" />,
  ok: <path d="M4 12.5l5 5L20 6.5" />,
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
  lock: <><rect x="5" y="11" width="14" height="9" rx="2" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></>,
  globe: <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c3 3 3.5 6 3.5 9s-.5 6-3.5 9c-3-3-3.5-6-3.5-9S9 6 12 3z" /></>,
  chev: <path d="M7 10l5 5 5-5" />,
  pause: <path d="M8 5v14M16 5v14" />,
  play: <path d="M8 5l11 7-11 7z" />,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21c1-5 4-7 8-7s7 2 8 7" /></>,
  snd: <path d="M4 9v6h4l5 4V5L8 9zM16 9c1.5 1.5 1.5 4.5 0 6M18.5 6.5c3 3 3 8 0 11" />,
  mute: <path d="M4 9v6h4l5 4V5L8 9zM17 9.5l5 5M22 9.5l-5 5" />,
  out: <path d="M14 4h5v16h-5M4 12h11M11 8l4 4-4 4" />,
  warn: <><circle cx="12" cy="12" r="9" /><path d="M12 7v6M12 16.5v.2" /></>,
  stop: <rect x="6" y="6" width="12" height="12" rx="2" />,
  paper: <path d="M6 3h9l4 4v14H6zM15 3v4h4M9 12h7M9 16h7" />,
  water: <path d="M12 3c4 5 6 8 6 11a6 6 0 0 1-12 0c0-3 2-6 6-11z" />,
  road: <path d="M8 3L4 21M16 3l4 18M12 4v3M12 11v3M12 18v3" />,
  light: <path d="M9 18h6M10 21h4M8 14a6 6 0 1 1 8 0c-1 1-1 2-1 4H9c0-2 0-3-1-4z" />,
  bin: <path d="M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14" />,
  dl: <path d="M12 4v11M7 10l5 5 5-5M5 20h14" />,
  home: <path d="M4 11l8-7 8 7M6 9.5V20h12V9.5M10 20v-6h4v6" />,
  list: <path d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01" />,
  help: <><circle cx="12" cy="12" r="9" /><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17h.01" /></>,
} satisfies Record<string, ReactNode>;
export type IconName = keyof typeof SHAPES;

export default function Icon({ name }: { name: IconName }) {
  return <svg className="i" viewBox="0 0 24 24" aria-hidden="true" focusable="false">{SHAPES[name]}</svg>;
}
