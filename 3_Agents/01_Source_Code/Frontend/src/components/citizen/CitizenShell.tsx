"use client";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import SiteFooter from "@/components/site/SiteFooter";
import SiteHeader from "@/components/site/SiteHeader";
import { useI18n } from "@/hooks/useI18n";
import { useOnline } from "@/hooks/useOnline";

const FULL_WIDTH = ["/", "/chat", "/my-complaints"]; // these pages draw their own sections

export default function CitizenShell({ children }: { children: ReactNode }) {
  const { t, lang } = useI18n();
  const online = useOnline();
  const path = usePathname();
  const full = FULL_WIDTH.includes(path) || path.startsWith("/citizen"); // the dashboard draws its own layout
  return (
    <div lang={lang} className="tm theme-citizen flex min-h-dvh flex-col">
      <a href="#main" className="sr-only-focusable absolute left-2 top-2 z-50 rounded bg-white px-3 py-2 font-semibold">{t.skipToContent}</a>
      <SiteHeader />
      {!online && (
        <div role="status" className="bg-saffron-100 px-4 py-2 text-center font-semibold text-saffron-700">{t.offlineTitle}. {t.errNetwork}</div>
      )}
      <main id="main" tabIndex={-1} className={full ? "flex-1" : "plain"}>
        {full ? children : <div className="mx-auto w-full max-w-3xl px-4">{children}</div>}
      </main>
      <SiteFooter />
    </div>
  );
}
