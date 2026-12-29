"use client";
import Link from "next/link";
import { useState } from "react";
import { findPlace, TOWNS, useMapData } from "@/components/maps/geo";
import NandedMap, { type Pin } from "@/components/maps/NandedMap";
import LoadState from "@/components/shared/LoadState";
import { useDepartmentName } from "@/hooks/useDepartmentName";
import { useLoad } from "@/hooks/useLoad";
import { useMe } from "@/hooks/useMe";
import { useNow } from "@/hooks/useNow";
import { useStaffText } from "@/lib/staff-text";
import { COLOR, deadlineOf, isOpen, plural, worst } from "@/lib/work";
import { getCategories, listAllGrievances } from "@/services/complaint.service";
import type { StaffView } from "@/types/api";
import { slaText } from "@/utils/format";

/** Where should I go today? Only this officer's department, only complaints with a public place. */
export default function VisitPlanPage() {
  const me = useMe();
  const now = useNow();
  const { x, lang } = useStaffText();
  const dept = useDepartmentName(me?.department_id);
  const { data: geo } = useMapData();
  const [taluka, setTaluka] = useState<string | null>(null);
  const load = useLoad(async () => {
    const [rows, cats] = await Promise.all([listAllGrievances(500), getCategories()]);
    return { rows, sla: new Map(cats.map((c) => [c.category_id, c.sla_days])) };
  }, me?.id ?? "");
  if (me && me.role !== "OFFICER") return <p className="card">{x("This page is for department officers.")}</p>;
  return (
    <div className="space-y-5">
      <div className="text-brand-800"><p className="font-semibold">{dept}</p><h1 className="text-3xl font-semibold sm:text-4xl">{x("Visit plan")}</h1>
        <p>{x("Plan one trip and finish many complaints.")}</p></div>
      <LoadState {...load}>
        {({ rows, sla }) => {
          const state = (g: StaffView) => deadlineOf(g, sla.get(g.category_id) ?? 1, now);
          const mine = rows.filter((g) => isOpen(g) && !g.sensitive && g.taluka && TOWNS[g.taluka]);
          const talukas = Object.keys(TOWNS).map((t) => ({ t, v: mine.filter((g) => g.taluka === t) })).filter((x) => x.v.length)
            .sort((a, b) => b.v.filter((g) => state(g) === "late").length * 2 + b.v.length - a.v.filter((g) => state(g) === "late").length * 2 - a.v.length);
          const stops = taluka && geo ? route(taluka, talukas.find((x) => x.t === taluka)?.v ?? [], geo) : [];
          const pin = (v: StaffView[]) => { const c = COLOR[worst(v.map(state))]; return { color: c.bg, ink: c.ink }; };
          const pins: Pin[] = taluka
            ? stops.map((s, i) => ({ id: s.name, lat: s.lat, lng: s.lng, text: String(i + 1), name: s.name === "Village not given" ? x("Village not given") : s.name, approx: !s.ok, ...pin(s.v) }))
            : talukas.map(({ t, v }) => ({ id: t, lat: TOWNS[t][0], lng: TOWNS[t][1], text: String(v.length), name: t, ...pin(v), onClick: () => setTaluka(t) }));
          const has = (t: string) => talukas.some((x) => x.t === t);
          if (!mine.length) return <p className="card">{x("No open complaint of your department has a place to visit.")}</p>;
          return (
            <div className="grid gap-4 rounded-3xl bg-white p-3 lg:grid-cols-[1fr_22rem]">
              <NandedMap tone="officer" label={x("Map with the places your department must visit")} pins={pins} route={!!taluka} selected={taluka} onSelect={setTaluka} canSelect={has}
                         fill={(t) => (t === taluka ? "#fffaee" : has(t) ? "#ffffff" : "#e7f1ee")} resetText={x("Show all places")}
                         legend={<>{(["late", "soon", "ok"] as const).map((k) => (
                           <span key={k} className="flex items-center gap-1"><i className="h-3.5 w-3.5 rounded-full" style={{ background: COLOR[k].bg }} />{x({ late: "Late", soon: "Due soon", ok: "On time" }[k])}</span>))}
                           <span className="flex items-center gap-1"><i className="h-3.5 w-3.5 rounded-full border-2 border-dashed border-brand-800" />{x("Place is approximate")}</span></>} />
              <div className="space-y-2 rounded-3xl bg-brand-100 p-4 lg:max-h-[600px] lg:overflow-y-auto" aria-live="polite">
                {!taluka ? (
                  <>
                    <h2 className="text-2xl font-semibold">{x("Where to go first")}</h2>
                    {talukas.map(({ t, v }, i) => {
                      const late = v.filter((g) => state(g) === "late").length;
                      return (
                        <button key={t} type="button" onClick={() => setTaluka(t)} className={`flex w-full cursor-pointer items-center justify-between gap-2 rounded-xl px-4 py-3 text-left ${i ? "bg-white" : "bg-saffron-500"}`}>
                          <span><b>{t}</b><span className="block text-sm">{plural(v.length, x("complaint"), x("complaints"))}{late ? x(", {n} late", { n: late }) : ""}</span></span>
                          {i === 0 && <span className="rounded-lg bg-ink px-3 py-1 text-sm font-semibold text-white">{x("Start here")}</span>}
                        </button>);
                    })}
                  </>
                ) : (
                  <>
                    <h2 className="text-2xl font-semibold">{x("Visit to {place}", { place: taluka })}</h2>
                    <p>{plural(stops.length, x("stop"), x("stops"))}, {plural(stops.reduce((n, s) => n + s.v.length, 0), x("complaint"), x("complaints"))}</p>
                    <ol className="space-y-3">
                      {stops.map((s, i) => {
                        const c = pin(s.v);
                        return (
                          <li key={s.name} className="flex gap-3">
                            <b className="grid h-8 w-8 shrink-0 place-items-center rounded-full" style={{ background: c.color, color: c.ink }}>{i + 1}</b>
                            <div className="min-w-0 flex-1 space-y-1">
                              <b>{s.name === "Village not given" ? x("Village not given") : s.name}</b>{!s.ok && <span className="block text-sm text-muted">{x("Place is approximate on the map")}</span>}
                              {s.v.map((g) => (
                                <Link key={g.grievance_id} href={`/complaints/${g.grievance_id}`} className="flex min-h-11 items-center justify-between gap-2 rounded-lg bg-white p-3 text-sm font-semibold text-ink no-underline">
                                  <span>{g.subcategory ?? g.category}</span>
                                  <span className={`whitespace-nowrap ${state(g) === "late" ? "text-red-700" : state(g) === "soon" ? "text-saffron-700" : ""}`}>{slaText(g.sla_due_at, now, lang).text}</span>
                                </Link>))}
                            </div>
                          </li>);
                      })}
                    </ol>
                  </>
                )}
              </div>
            </div>
          );
        }}
      </LoadState>
    </div>
  );
}

interface Stop { name: string; v: StaffView[]; lat: number; lng: number; ok: boolean }
/** Group by village, then always go to the nearest next stop, starting from the taluka town. */
function route(taluka: string, rows: StaffView[], geo: Parameters<typeof findPlace>[0]): Stop[] {
  const groups = new Map<string, StaffView[]>();
  rows.forEach((g) => { const n = g.locality?.trim() || "Village not given"; groups.set(n, [...(groups.get(n) ?? []), g]); });
  const rest = [...groups].map(([name, v], i) => ({ name, v, ...findPlace(geo, taluka, name, TOWNS[taluka], i) }));
  const out: Stop[] = [];
  let [lat, lng] = TOWNS[taluka];
  const far = (s: Stop) => Math.hypot(s.lat - lat, s.lng - lng);
  while (rest.length) {
    rest.sort((a, b) => far(a) - far(b));
    const next = rest.shift()!;
    out.push(next);
    [lat, lng] = [next.lat, next.lng];
  }
  return out;
}
