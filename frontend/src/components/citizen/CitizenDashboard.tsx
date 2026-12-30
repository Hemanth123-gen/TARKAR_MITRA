"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import type { ReactNode } from "react";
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

/** Citizen dashboard: sidebar (Overview, My complaints, My details, Help). Login / sign-up first if needed. */
export default function CitizenDashboard({ children }: { children: ReactNode }) {
  const { s, t } = useSite();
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
    <div className="w cdash">
      <nav className="sbar" aria-label={s("acc")}>
        {me && <div className="who"><b>{me.name || me.username}</b>
          {me.username && <span style={{ display: "block" }}>{s("unameL")}: {me.username}</span>}
          <span>{me.mobile}</span></div>}
        {ITEMS.map(([href, key, icon]) => (
          <Link key={href} href={href} aria-current={path === href ? "page" : undefined}><Icon name={icon} /><span>{s(key)}</span></Link>
        ))}
        {me && <button type="button" className="out" onClick={async () => { await signOutCitizen(); router.push("/"); }}><Icon name="out" /><span>{s("out")}</span></button>}
      </nav>
      <div className="cmain">{children}</div>
    </div>
  );
}
