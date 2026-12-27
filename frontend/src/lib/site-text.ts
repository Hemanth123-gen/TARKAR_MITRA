"use client";
// Text of the landing page and the citizen page: [English, Marathi, Hindi] in data/site-text.json.
// REVIEW: Marathi and Hindi need a native-speaker check, same as lib/i18n.ts.
import NAMES from "@/data/service-names.json";
import TEXT from "@/data/site-text.json";
import { useI18n } from "@/hooks/useI18n";
import type { Lang } from "@/lib/i18n";

export type SiteKey = keyof typeof TEXT;
const COLUMN: Record<Lang, number> = { en: 0, mr: 1, hi: 2 };

export const siteText = (lang: Lang) => (k: SiteKey) => TEXT[k][COLUMN[lang]];
export type SiteText = ReturnType<typeof siteText>;

/** Category, problem and department names come from the API in English; citizens read them in their own language. */
export function serviceName(lang: Lang, s: string | null | undefined): string {
  if (!s || lang === "en") return s ?? "";
  return (NAMES as Record<string, string[]>)[s]?.[COLUMN[lang] - 1] ?? s;
}

export function useSite() {
  const { lang, t } = useI18n();
  return { lang, t, s: siteText(lang) };
}
