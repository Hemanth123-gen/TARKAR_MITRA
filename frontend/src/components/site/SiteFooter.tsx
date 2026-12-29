"use client";
import Link from "next/link";
import Logo from "@/components/shared/Logo";
import { REPORT } from "@/components/home/ProblemHeap";
import { useSiteLinks } from "@/hooks/useSiteLinks";
import { useSite } from "@/lib/site-text";

export default function SiteFooter() {
  const { s, t } = useSite();
  const { status } = useSiteLinks();
  return (
    <footer className="ft">
      <div className="w fgx">
        <div><Link className="logo" href="/"><Logo /><span>{s("name")}</span></Link><p>{s("fA")}</p></div>
        <nav aria-label={s("f1h")}><h3>{s("f1h")}</h3><Link href="/#problem">{s("nNum")}</Link><Link href="/#why">{s("nWhy")}</Link><Link href="/#story">{s("nStory")}</Link><Link href="/#app">{s("nApp")}</Link></nav>
        <nav aria-label={s("f2h")}><h3>{s("f2h")}</h3><Link href="/#login">{s("login")}</Link><Link href="/chat">{s("speak")}</Link><Link href="/citizen/complaints">{s("nMine")}</Link><Link href="/tracking">{t.trackTitle}</Link><Link href="/#get-app">{s("getN")}</Link></nav>
        <nav aria-label={s("f3h")}>
          <h3>{s("f3h")}</h3>
          <a href={REPORT} target="_blank" rel="noopener">{s("rep")}</a>
          <Link href="/privacy">{s("priv")}</Link>
          <Link href="/trust-centre">{t.footerTrust}</Link>
          {status && <a href={status} rel="noopener">{t.footerStatus}</a>}
          <Link href="/officer">{t.footerStaff}</Link>
        </nav>
      </div>
    </footer>
  );
}
