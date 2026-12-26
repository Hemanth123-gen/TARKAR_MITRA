"use client";
import PrivacyNotice from "@/components/citizen/PrivacyNotice";
import { useI18n } from "@/hooks/useI18n";
import { LANGS } from "@/lib/i18n";

export default function PrivacyPage() {
  const { t, lang } = useI18n();
  const others = LANGS.filter((l) => l.code !== lang);
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-brand-800">{t.privacyTitle}</h1>
      <section className="card"><PrivacyNotice lang={lang} /></section>
      {others.map((l) => (
        <details key={l.code} className="card">
          <summary className="min-h-11 cursor-pointer font-semibold" lang={l.code}>{l.label}</summary>
          <div className="mt-3"><PrivacyNotice lang={l.code} /></div>
        </details>
      ))}
    </div>
  );
}
