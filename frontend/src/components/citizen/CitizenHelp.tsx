"use client";
import Link from "next/link";
import { useSite, type SiteKey } from "@/lib/site-text";

const QUESTIONS = [1, 2, 3, 4, 5] as const;

/** Help: common questions in the citizen's language, and where to read more. */
export default function CitizenHelp() {
  const { s, t } = useSite();
  return (
    <>
      <h1>{s("helpH")}</h1>
      <p className="lead">{s("helpP")}</p>
      <div className="faq">
        {QUESTIONS.map((i) => (
          <details key={i} open={i === 1}><summary>{s(`hq${i}` as SiteKey)}</summary><p>{s(`ha${i}` as SiteKey)}</p></details>
        ))}
      </div>
      <div className="card2"><h2 className="h3">{s("hLinks")}</h2>
        <p><Link href="/chat">{s("speak")}</Link></p>
        <p><Link href="/tracking">{t.trackTitle}</Link></p>
        <p><Link href="/privacy">{s("priv")}</Link></p>
      </div>
    </>
  );
}
