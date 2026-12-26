"use client";
import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";

function ActionCard({ href, title, hint, icon, primary }: {
  href: string; title: string; hint: string; icon: string; primary?: boolean;
}) {
  return (
    <Link
      href={href}
      className={`flex min-h-24 items-center gap-4 rounded-xl border-2 p-4 no-underline shadow-sm transition-colors ${
        primary ? "border-brand-700 bg-brand-600 text-white hover:bg-brand-700"
          : "border-gray-300 bg-white text-ink hover:border-brand-600 hover:bg-brand-50"
      }`}
    >
      <span aria-hidden="true" className="text-4xl">{icon}</span>
      <span>
        <span className="block text-xl font-bold">{title}</span>
        <span className={`block text-base ${primary ? "text-white" : "text-muted"}`}>{hint}</span>
      </span>
    </Link>
  );
}

export default function LandingPage() {
  const { t } = useI18n();
  const steps = [t.step1, t.step2, t.step3, t.step4];
  return (
    <div className="space-y-8">
      <section aria-labelledby="hero">
        <h1 id="hero" className="text-3xl font-bold text-brand-800 sm:text-4xl">{t.appName}</h1>
        <p className="mt-2 text-lg">{t.tagline}</p>
      </section>
      <nav aria-label={t.home} className="grid gap-4">
        <ActionCard href="/chat" title={t.fileComplaint} hint={t.fileComplaintHint} icon="📝" primary />
        <ActionCard href="/tracking" title={t.trackComplaint} hint={t.trackComplaintHint} icon="🔎" />
        <ActionCard href="/my-complaints" title={t.myComplaints} hint={t.myComplaintsHint} icon="📱" />
      </nav>
      <section aria-labelledby="how" className="card">
        <h2 id="how" className="text-xl font-bold">{t.howItWorks}</h2>
        <ol className="mt-3 space-y-2">
          {steps.map((s, i) => (
            <li key={i} className="flex gap-3">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-600 font-bold text-white" aria-hidden="true">
                {i + 1}
              </span>
              <span>{s}</span>
            </li>
          ))}
        </ol>
        <p className="mt-4 rounded-lg bg-brand-50 p-3 font-semibold text-brand-800">{t.neverRejected}</p>
      </section>
    </div>
  );
}
