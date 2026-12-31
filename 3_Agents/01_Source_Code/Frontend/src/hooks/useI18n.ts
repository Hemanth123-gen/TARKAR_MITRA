"use client";
import { useCallback, useEffect, useSyncExternalStore } from "react";
import { DEFAULT_LANG, DICTS, LANGS, type Dict, type Lang } from "@/lib/i18n";

// The chosen language is a preference, not personal data: kept in localStorage so it survives reloads.
const KEY = "tm_lang";
const listeners = new Set<() => void>();

function read(): Lang {
  try {
    const v = window.localStorage.getItem(KEY);
    if (v && LANGS.some((l) => l.code === v)) return v as Lang;
  } catch {
    /* storage blocked */
  }
  return DEFAULT_LANG;
}

function subscribe(l: () => void) {
  listeners.add(l);
  const onStorage = (e: StorageEvent) => {
    if (e.key === KEY) l();
  };
  window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(l);
    window.removeEventListener("storage", onStorage);
  };
}

export function setLanguage(lang: Lang) {
  try {
    window.localStorage.setItem(KEY, lang);
  } catch {
    /* storage blocked: still switch for this page */
  }
  listeners.forEach((l) => l());
}

export function useI18n(): { lang: Lang; t: Dict; setLang: (l: Lang) => void } {
  const lang = useSyncExternalStore(subscribe, read, () => DEFAULT_LANG);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  const setLang = useCallback((l: Lang) => setLanguage(l), []);
  return { lang, t: DICTS[lang], setLang };
}
