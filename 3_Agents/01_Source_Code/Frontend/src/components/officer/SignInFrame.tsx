"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import Logo from "@/components/shared/Logo";
import { STAFF_LANGS, useStaffText } from "@/lib/staff-text";

export type SignInAs = "officer" | "admin";

const COPY: Record<SignInAs, { title: string; lead: string; other: { href: string; label: string } }> = {
  officer: { title: "Officer sign in", lead: "Serve the people of Nanded district.", other: { href: "/admin", label: "Administrator sign in" } },
  admin: { title: "Administrator sign in", lead: "Work for the whole district.", other: { href: "/officer", label: "Officer sign in" } },
};

/** Principles from the orders and the rule of Chhatrapati Shivaji Maharaj, in our own words (not quotations). */
const RULES: [string, string][] = [
  ["The farmer and the citizen come first", "Do not take even a blade of grass from the people without paying. Their work and their property are protected."],
  ["Every woman is respected and protected", "A complaint about a woman's safety is handled first, in confidence, whoever the accused is."],
  ["The same justice for the powerful and the poor", "Rank, money or influence never changes how a complaint is decided."],
  ["Public money is a trust", "No bribe, no favour, no waste. Officers serve for their salary, not for gifts."],
  ["Act in time, keep the record true", "Answer within the time limit and write down every step honestly."],
];

/** Staff sign-in page. Photo of the Sahyadri hills from Pratapgad behind; officers also see the rules of service
 *  next to a 17th-century portrait of Chhatrapati Shivaji Maharaj. Officers green, administrator maroon. */
export default function SignInFrame({ as, children }: { as: SignInAs; onChange?(a: SignInAs): void; children: ReactNode }) {
  const c = COPY[as];
  const { x, lang, setLang } = useStaffText();
  return (
    <div className={`theme-${as} signin sg`} lang={lang}>
      <header className="sg-top">
        <Link href="/" className="sg-brand"><Logo size={30} light /><span><b>Takrar Mitra</b><small>{x("Nanded District Grievance Cell")}</small></span></Link>
        <div className="sg-langs" role="radiogroup" aria-label={x("Language")}>
          {STAFF_LANGS.map((l) => (
            <button key={l.code} type="button" role="radio" aria-checked={lang === l.code} lang={l.code}
                    className={lang === l.code ? "on" : ""} onClick={() => setLang(l.code)}>{l.label}</button>
          ))}
        </div>
      </header>

      <main id="main" className={`sg-main${as === "officer" ? "" : " sg-solo"}`}>
        {as === "officer" && (
          <section className="sg-rules" aria-labelledby="sg-rules-t">
            <figure className="sg-portrait">
              {/* eslint-disable-next-line @next/next/no-img-element -- a fixed, local picture, already web-sized */}
              <img src="/staff/shivaji.webp" alt="Chhatrapati Shivaji Maharaj, portrait painted in the 17th century" width={900} height={1268} />
            </figure>
            <div>
              <p className="sg-kicker">छत्रपती शिवाजी महाराज</p>
              <h2 id="sg-rules-t">{x("Rules of service")}</h2>
              <p className="sg-note">{x("Inspired by the orders and the rule of Chhatrapati Shivaji Maharaj. Summarised in our own words.")}</p>
              <ol className="sg-list">
                {RULES.map(([head, body]) => <li key={head}><b>{x(head)}</b><span>{x(body)}</span></li>)}
              </ol>
            </div>
          </section>
        )}

        <section className="sg-card" aria-labelledby="sg-title">
          <h1 id="sg-title">{x(c.title)}</h1>
          <p className="sg-lead">{x(c.lead)}</p>
          {children}
          <p className="signin-switch"><Link href={c.other.href}>{x(c.other.label)}</Link></p>
        </section>
      </main>

      <footer className="sg-credit">
        {x("Pictures")}: Pratapgad — Rohanguj2; Shivneri fort (dashboard) — Swayamjeet201;{" "}
        <a href="https://creativecommons.org/licenses/by-sa/4.0/" rel="license noopener">CC BY-SA 4.0</a>
        {as === "officer" && <> · Chhatrapati Shivaji Maharaj, 17th-century portrait — British Museum, public domain</>}
        {" "}· <a href="https://commons.wikimedia.org/" rel="noopener">Wikimedia Commons</a>
      </footer>
    </div>
  );
}
