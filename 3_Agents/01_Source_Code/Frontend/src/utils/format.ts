import type { Lang } from "@/lib/i18n";

const LOCALE: Record<Lang, string> = { mr: "mr-IN", hi: "hi-IN", en: "en-IN" };

export function formatDate(iso: string | null | undefined, lang: Lang = "en", withTime = true): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat(LOCALE[lang], {
    day: "numeric", month: "short", year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
    timeZone: "Asia/Kolkata",
    numberingSystem: "latn",
  }).format(d);
}

/** "in 3 h" / "2 d overdue" for SLA columns (staff screens, English). */
const SLA_WORDS: Record<Lang, { d: string; h: string; min: string; late: (s: string) => string; within: (s: string) => string }> = {
  en: { d: "d", h: "h", min: "min", late: (s) => `${s} overdue`, within: (s) => `in ${s}` },
  mr: { d: "दिवस", h: "तास", min: "मिनिटे", late: (s) => `${s} उशीर`, within: (s) => `${s} मध्ये` },
  hi: { d: "दिन", h: "घंटे", min: "मिनट", late: (s) => `${s} देरी`, within: (s) => `${s} में` },
};

export function slaText(iso: string | null | undefined, now = Date.now(), lang: Lang = "en"): { text: string; overdue: boolean } {
  if (!iso) return { text: "—", overdue: false };
  const w = SLA_WORDS[lang];
  const diff = new Date(iso).getTime() - now;
  const abs = Math.abs(diff);
  const h = Math.round(abs / 3600000);
  const span = h >= 48 ? `${Math.round(h / 24)} ${w.d}` : h >= 1 ? `${h} ${w.h}` : `${Math.max(1, Math.round(abs / 60000))} ${w.min}`;
  return diff < 0 ? { text: w.late(span), overdue: true } : { text: w.within(span), overdue: false };
}

export function pct(x: number | null | undefined): string {
  return typeof x === "number" ? `${Math.round(x * 100)}%` : "—";
}

/** Extract the token from a pasted tracking link ("https://site/t/<token>") or a bare token. */
export function tokenFromInput(input: string): string | null {
  const s = input.trim();
  if (!s) return null;
  let candidate = s;
  try {
    const u = new URL(s);
    const m = u.pathname.match(/\/t\/([^/?#]+)/);
    if (!m) return null;
    candidate = decodeURIComponent(m[1]);
  } catch {
    const m = s.match(/\/t\/([^/?#\s]+)/);
    if (m) candidate = m[1];
  }
  return /^[A-Za-z0-9_-]{16,64}$/.test(candidate) ? candidate : null;
}

/** Same-origin path for a tracking link returned by the API (so it also works on localhost / staging). */
export function trackingPath(link: string | null | undefined): string | null {
  const token = link ? tokenFromInput(link) : null;
  return token ? `/t/${token}` : null;
}

export function normalizeMobile(input: string): string | null {
  const digits = input.replace(/\D/g, "");
  const ten = digits.length === 12 && digits.startsWith("91") ? digits.slice(2)
    : digits.length === 11 && digits.startsWith("0") ? digits.slice(1) : digits;
  return /^[6-9]\d{9}$/.test(ten) ? ten : null;
}
