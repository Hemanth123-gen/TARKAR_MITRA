"use client";
import Link from "next/link";
import type { ReactNode } from "react";
import { boxOf, pathOf, useMapData } from "@/components/maps/geo";
import Logo from "@/components/shared/Logo";

export type SignInAs = "officer" | "admin";
const TEXT: Record<SignInAs, string> = {
  officer: "See only the complaints of your department.",
  admin: "Compare all talukas and departments.",
};
const SHADES: Record<SignInAs, string[]> = {
  officer: ["#14494b", "#1b6e6b", "#2c8581", "#c99a35"],
  admin: ["#7a1a49", "#a11d57", "#c44577", "#c99a35"],
};

/** Full-page frame for staff sign-in. The background is the real map of the 16 talukas. */
export default function SignInFrame({ as, onChange, children }: { as: SignInAs; onChange(a: SignInAs): void; children: ReactNode }) {
  const { data } = useMapData();
  const b = data ? boxOf(Object.values(data.tal).flat()) : null;
  const tab = "flex min-h-14 flex-1 items-center justify-center rounded-xl px-2 font-semibold no-underline";
  return (
    <div className={`theme-${as} relative isolate flex min-h-dvh flex-col overflow-hidden`} style={{ background: "var(--color-brand-800)" }}>
      {b && (
        <svg aria-hidden="true" className="absolute -left-10 top-24 -z-10 h-[110%] w-[75%] max-w-5xl opacity-90"
             viewBox={`${b.x0} ${b.y0} ${b.x1 - b.x0} ${b.y1 - b.y0}`} preserveAspectRatio="xMidYMin slice">
          {Object.entries(data?.tal ?? {}).map(([n, r], i) => (
            <path key={n} d={pathOf(r)} fill={SHADES[as][(i * 7) % 4]} stroke="var(--color-brand-800)" strokeWidth="6" />
          ))}
        </svg>
      )}
      <header className="px-4 py-4 sm:px-10">
        <Link href="/" className="inline-flex min-h-11 items-center gap-2 text-lg font-bold text-white no-underline"><Logo size={34} light />Takrar Mitra</Link>
      </header>
      <main id="main" className="mx-auto grid w-full max-w-7xl flex-1 content-start gap-6 px-4 pb-10 sm:px-10 lg:grid-cols-[1fr_27rem] lg:content-center">
        <div className="text-white">
          <h1 className="text-4xl font-semibold sm:text-6xl">Welcome back</h1>
          <p className="mt-2 max-w-xs text-lg">{TEXT[as]}</p>
        </div>
        <div className="space-y-5 rounded-3xl bg-white p-5 sm:p-8">
          <div role="group" aria-label="Who is signing in?" className="flex gap-2">
            <Link href="/my-complaints" className={`${tab} bg-saffron-100 text-ink`}>Citizen</Link>
            <button type="button" aria-pressed={as === "officer"} onClick={() => onChange("officer")}
                    className={`${tab} ${as === "officer" ? "bg-[#0b3537] text-white" : "bg-[#ddefeb] text-ink"}`}>Officer</button>
            <button type="button" aria-pressed={as === "admin"} onClick={() => onChange("admin")}
                    className={`${tab} ${as === "admin" ? "bg-[#5a0f33] text-white" : "bg-[#f8e0e9] text-ink"}`}>Admin</button>
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}
