"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import LanguageSwitch from "@/components/shared/LanguageSwitch";
import Logo from "@/components/shared/Logo";
import { useI18n } from "@/hooks/useI18n";
import { useOnline } from "@/hooks/useOnline";
import { useSiteLinks } from "@/hooks/useSiteLinks";

export default function CitizenShell({ children }: { children: ReactNode }) {
  const { t, lang } = useI18n();
  const online = useOnline();
  const links = useSiteLinks();
  return (
    <div lang={lang} className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only-focusable absolute left-2 top-2 z-50 rounded bg-white px-3 py-2 font-semibold">
        {t.skipToContent}
      </a>
      <div className="h-1.5 bg-saffron-500" aria-hidden="true" />
      <header className="border-b border-gray-200 bg-white">
        <div className="mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <Link href="/" className="flex min-h-11 items-center gap-3 no-underline" aria-label={`${t.appName} — ${t.home}`}>
            <Logo />
            <span className="leading-tight">
              <span className="block text-xl font-bold text-brand-700">{t.appName}</span>
              <span className="block text-sm text-muted">{t.district}</span>
            </span>
          </Link>
          <LanguageSwitch />
        </div>
      </header>
      {!online && (
        <div role="status" className="bg-saffron-100 px-4 py-2 text-center font-semibold text-saffron-700">
          {t.offlineTitle}. {t.errNetwork}
        </div>
      )}
      <main id="main" tabIndex={-1} className="mx-auto w-full max-w-3xl flex-1 px-4 py-6">
        {children}
      </main>
      <footer className="border-t border-gray-200 bg-gray-50">
        <div className="mx-auto flex max-w-3xl flex-col gap-2 px-4 py-5 text-sm text-muted">
          <p>{t.footerAi}</p>
          <nav aria-label="Footer" className="flex flex-wrap gap-x-5 gap-y-1">
            <Link className="inline-flex min-h-11 items-center text-brand-700 underline" href="/privacy">{t.footerPrivacy}</Link>
            {links.status && (
              <a className="inline-flex min-h-11 items-center text-brand-700 underline" href={links.status} rel="noopener">
                {t.footerStatus}
              </a>
            )}
            <Link className="inline-flex min-h-11 items-center text-brand-700 underline" href="/trust-centre">{t.footerTrust}</Link>
            <Link className="inline-flex min-h-11 items-center text-brand-700 underline" href="/login">{t.footerStaff}</Link>
          </nav>
          <p>© {t.district}</p>
        </div>
      </footer>
    </div>
  );
}
