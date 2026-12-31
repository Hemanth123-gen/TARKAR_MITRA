"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useSyncExternalStore, type ReactNode } from "react";
import DetailsForm from "@/components/citizen/DetailsForm";
import CitizenAuthForm from "@/components/citizen/CitizenAuthForm";
import Spinner from "@/components/shared/Spinner";
import Icon, { type IconName } from "@/components/site/Icon";
import { useCitizen } from "@/hooks/useCitizen";
import { signOutCitizen } from "@/lib/citizen-store";
import { useSite, type SiteKey } from "@/lib/site-text";

const ITEMS: [string, SiteKey, IconName][] = [
  ["/citizen", "sOv", "home"], ["/citizen/complaints", "nMine", "list"],
  ["/citizen/details", "sDet", "user"], ["/citizen/help", "sHelp", "help"],
];

// Sidebar open / closed, remembered on this device (not a secret; only a layout choice).
const NAV_KEY = "tm_citizen_nav";
const navSubs = new Set<() => void>();
function navOpen(): boolean {
  try {
    return window.localStorage.getItem(NAV_KEY) !== "0";
  } catch {
    return true;
  }
}
function setNavOpen(open: boolean) {
  try {
    window.localStorage.setItem(NAV_KEY, open ? "1" : "0");
  } catch {
    /* storage blocked: the choice lasts until reload */
  }
  navSubs.forEach((f) => f());
}
function subscribeNav(f: () => void) {
  navSubs.add(f);
  return () => { navSubs.delete(f); };
}
const NAV_LABEL = { en: ["Hide menu", "Show menu"], mr: ["मेनू लपवा", "मेनू दाखवा"], hi: ["मेनू छिपाएँ", "मेनू दिखाएँ"] } as const;

/** Citizen dashboard: sidebar (Overview, My complaints, My details, Help). Login / sign-up first if needed. */
export default function CitizenDashboard({ children }: { children: ReactNode }) {
  const { s, t, lang } = useSite();
  const open = useSyncExternalStore(subscribeNav, navOpen, () => true);
  const navLabel = (NAV_LABEL[lang as keyof typeof NAV_LABEL] ?? NAV_LABEL.en)[open ? 0 : 1];
  const c = useCitizen();
  const path = usePathname();
  const router = useRouter();
  if (c.status === "unknown" || c.status === "loading") return <div className="w cdash-wait"><Spinner label={t.loading} /></div>;
  if (c.status === "anon" && path !== "/citizen/help") {
    return (
      <section className="mine"><div className="w acc-in">
        <h1>{s("dashLogin")}</h1><p className="lead">{s("dashLoginP")}</p>
        <CitizenAuthForm solo />
      </div></section>
    );
  }
  if (c.status === "ready" && c.me.needs_details) {
    return (
      <section className="mine"><div className="w acc-in">
        <DetailsForm mode="complete" initial={{ name: c.me.name, language: c.me.language as "mr" | "hi" | "en" }} />
      </div></section>
    );
  }
  const me = c.status === "ready" ? c.me : null;
  return (
    <div className={`w cdash${open ? "" : " shut"}`}>
      <nav className="sbar" aria-label={s("acc")}>
        <button type="button" className="sbt" aria-expanded={open} aria-controls="cnav-items" title={navLabel}
                onClick={() => setNavOpen(!open)}><Icon name="menu" /><span>{navLabel}</span></button>
        <div id="cnav-items" className="sitems">
          {me && <div className="who"><b>{me.name || me.username}</b>
            {me.username && <span style={{ display: "block" }}>{s("unameL")}: {me.username}</span>}
            <span>{me.mobile}</span></div>}
          {ITEMS.map(([href, key, icon]) => (
            <Link key={href} href={href} title={open ? undefined : s(key)} aria-current={path === href ? "page" : undefined}><Icon name={icon} /><span>{s(key)}</span></Link>
          ))}
          {me && <button type="button" className="out" onClick={async () => { await signOutCitizen(); router.push("/"); }}><Icon name="out" /><span>{s("out")}</span></button>}
        </div>
      </nav>
      <div className="cmain">{children}</div>
    </div>
  );
}
