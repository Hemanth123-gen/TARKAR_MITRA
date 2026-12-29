"use client";
import type { ReactNode } from "react";
import CitizenAuthForm from "@/components/citizen/CitizenAuthForm";
import Spinner from "@/components/shared/Spinner";
import { useCitizen } from "@/hooks/useCitizen";
import { useSite } from "@/lib/site-text";

/** Filing a complaint needs a citizen account: signed out -> create account (first) or log in, then the page. */
export default function RequireCitizen({ children }: { children: ReactNode }) {
  const { s, t } = useSite();
  const c = useCitizen();
  if (c.status === "unknown" || c.status === "loading") return <div className="w cdash-wait"><Spinner label={t.loading} /></div>;
  if (c.status !== "ready") {
    return (
      <section className="mine"><div className="w acc-in">
        <h1>{s("gateH")}</h1><p className="lead">{s("gateP")}</p>
        <CitizenAuthForm solo />
      </div></section>
    );
  }
  return <>{children}</>;
}
