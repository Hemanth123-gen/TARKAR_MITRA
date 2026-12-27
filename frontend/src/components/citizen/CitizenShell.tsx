"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { MAP_CREDIT } from "@/components/maps/geo";
import LanguageSwitch from "@/components/shared/LanguageSwitch";
import Logo from "@/components/shared/Logo";
import { useI18n } from "@/hooks/useI18n";
import { useOnline } from "@/hooks/useOnline";
import { useSiteLinks } from "@/hooks/useSiteLinks";
import { homeText } from "@/lib/home-text";

/** wide: the page draws its own full-width sections (home page). */
export default function CitizenShell({ children, wide = false }: { children: ReactNode; wide?: boolean }) {
  const { t, lang } = useI18n();
  const online = useOnline();
  const links = useSiteLinks();
  const pathname = usePathname();
  const width = wide || pathname === "/my-complaints" ? "max-w-6xl" : "max-w-3xl";
  return (
    <div lang={lang} className="theme-citizen flex min-h-dvh flex-col">
      <a href="#main" className="sr-only-focusable absolute left-2 top-2 z-50 rounded bg-white px-3 py-2 font-semibold">
        {t.skipToContent}
      </a>
      <header className="bg-saffron-500">
        <div className={`mx-auto flex ${width} flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-3`}>
          <Link href="/" className="flex min-h-11 items-center gap-3 no-underline" aria-label={`${t.appName} — ${t.home}`}>
            <Logo />
            <span className="leading-tight">
              <span className="block text-xl font-bold text-ink">{t.appName}</span>
              <span className="block text-sm text-ink">{t.district}</span>
            </span>
          </Link>
          <nav aria-label={t.home} className="order-last flex w-full gap-1 text-sm font-semibold sm:order-none sm:ml-auto sm:w-auto">
            {([["/tracking", t.track], ["/my-complaints", t.myComplaints], ["/login", t.footerStaff]] as const).map(([href, label]) => (
              <Link key={href} href={href} aria-current={pathname === href ? "page" : undefined}
                    className={`inline-flex min-h-11 items-center rounded-xl px-3 text-ink no-underline ${pathname === href ? "bg-white" : "hover:bg-saffron-100"}`}>
                {label}
              </Link>
            ))}
          </nav>
          <LanguageSwitch />
        </div>
      </header>
      {!online && (
        <div role="status" className="bg-saffron-100 px-4 py-2 text-center font-semibold text-saffron-700">
          {t.offlineTitle}. {t.errNetwork}
        </div>
      )}
      <main id="main" tabIndex={-1} className={wide ? "flex-1" : `mx-auto w-full ${width} flex-1 px-4 py-6`}>
        {children}
      </main>
      <footer className="bg-white">
        <div className={`mx-auto flex ${width} flex-col gap-2 px-4 py-5 text-sm text-muted`}>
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
          <p>{homeText(lang)("Student project with sample data. Not an official government website.")}</p>
          {wide && <p>Photos: Pexels. Map: {MAP_CREDIT}</p>}
        </div>
      </footer>
    </div>
  );
}
