"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import Logo from "@/components/shared/Logo";

export type SignInAs = "officer" | "admin";

const COPY: Record<SignInAs, { title: string; mr: string; who: string; other: { href: string; label: string } }> = {
  officer: {
    title: "Officer sign in", mr: "अधिकारी लॉगिन",
    who: "For department officers, the sensitive-case officer and supervisors.",
    other: { href: "/admin", label: "District administrator? Sign in here" },
  },
  admin: {
    title: "Administrator sign in", mr: "प्रशासक लॉगिन",
    who: "For the district administrator account only.",
    other: { href: "/officer", label: "Department officer? Sign in here" },
  },
};

const FACTS = [
  ["Recorded", "Every sign-in and every action is written to the audit log."],
  ["Your desk only", "You see the complaints your role and department allow."],
  ["7-day session", "After 7 days you sign in again. Sign out on shared computers."],
];

/** Staff sign-in page: a plain office page (no illustration). Officers green, administrator maroon. */
export default function SignInFrame({ as, children }: { as: SignInAs; onChange?(a: SignInAs): void; children: ReactNode }) {
  const c = COPY[as];
  return (
    <div className={`theme-${as} signin`}>
      <div className="signin-rule" aria-hidden="true" />
      <header className="signin-top">
        <Link href="/" className="signin-brand"><Logo size={30} /><span>Takrar Mitra <span className="mr">· तक्रार मित्र</span></span></Link>
        <span className="signin-office">Nanded District · Grievance Cell <span className="mr">· नांदेड जिल्हा तक्रार निवारण कक्ष</span></span>
      </header>

      <main id="main" className="signin-main">
        <section className="signin-about" aria-label="About this page">
          <p className="signin-kicker">Staff area · कर्मचारी विभाग</p>
          <h1>{c.title}<span className="mr">{c.mr}</span></h1>
          <p className="signin-who">{c.who}</p>
          <dl className="signin-facts">
            {FACTS.map(([k, v]) => (
              <div key={k}><dt>{k}</dt><dd>{v}</dd></div>
            ))}
          </dl>
        </section>

        <section className="signin-form" aria-label={c.title}>
          {children}
          <p className="signin-switch"><Link href={c.other.href}>{c.other.label}</Link></p>
        </section>
      </main>

      <footer className="signin-foot">
        <span>Citizens: create an account and file a complaint on the <Link href="/">main site</Link>.</span>
        <Link href="/privacy">Privacy notice</Link>
      </footer>
    </div>
  );
}
