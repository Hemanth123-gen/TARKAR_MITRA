// Extra citizen text (home page story, sign-in choice). English is the key; Marathi and Hindi are in the JSON file.
// REVIEW: Marathi and Hindi need a native-speaker check, same as lib/i18n.ts.
import TEXT from "@/data/home-text.json";
import PLACES from "@/data/place-names.json";
import type { Lang } from "@/lib/i18n";

const pick = (table: Record<string, string[]>, s: string, lang: Lang) => (lang === "en" ? s : table[s]?.[lang === "mr" ? 0 : 1] ?? s);
export const homeText = (lang: Lang) => (s: string) => pick(TEXT, s, lang);
export const placeName = (lang: Lang, s: string) => pick(PLACES, s, lang);
