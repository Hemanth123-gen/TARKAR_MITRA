"use client";
import { LANGS } from "@/lib/i18n";
import { useI18n } from "@/hooks/useI18n";

export default function LanguageSwitch() {
  const { lang, setLang, t } = useI18n();
  return (
    <div role="group" aria-label={t.language} className="flex flex-wrap gap-1">
      {LANGS.map((l) => (
        <button
          key={l.code}
          type="button"
          lang={l.code}
          onClick={() => setLang(l.code)}
          aria-pressed={lang === l.code}
          className={`min-h-11 min-w-11 rounded-md border-2 px-3 text-sm font-semibold ${
            lang === l.code
              ? "border-brand-700 bg-brand-700 text-white"
              : "border-gray-300 bg-white text-ink hover:border-brand-600"
          }`}
        >
          {l.label}
        </button>
      ))}
    </div>
  );
}
