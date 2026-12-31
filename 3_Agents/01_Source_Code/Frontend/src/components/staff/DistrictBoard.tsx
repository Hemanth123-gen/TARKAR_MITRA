"use client";
import { useState } from "react";
import NandedMap from "@/components/maps/NandedMap";
import Tile from "@/components/staff/Tile";
import { useStaffText } from "@/lib/staff-text";
import { deadlineOf, isOpen } from "@/lib/work";
import type { Bottlenecks, Hotspots, Me, StaffView } from "@/types/api";

const RAMP = ["#fbe9f0", "#f2bfd2", "#e288a9", "#c44577", "#8d1746"];

/** Whole district: compare the 16 talukas and the departments. Officers never see this page. */
export default function DistrictBoard({ me, rows, spots, insight, names, slaDays, now }: {
  me: Me; rows: StaffView[]; spots: Hotspots | null; insight: Bottlenecks | null; names: Map<string, string>;
  slaDays: Map<string, number>; now: number;
}) {
  const { x: tr } = useStaffText();
  const [mode, setMode] = useState<"all" | "risk">("all");
  const [taluka, setTaluka] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const open = rows.filter(isOpen);
  const state = (g: StaffView) => deadlineOf(g, slaDays.get(g.category_id) ?? 1, now);
  const late = open.filter((g) => state(g) === "late").length;
  const soon = open.filter((g) => state(g) === "soon").length;
  // Sensitive tickets are never counted per department: a small number could point to a person.
  const by = new Map<string, StaffView[]>();
  open.filter((g) => !g.sensitive && g.department_id).forEach((g) => by.set(g.department_id!, [...(by.get(g.department_id!) ?? []), g]));
  const listed = [...by].map(([id, v]) => ({ id, n: v.length, late: v.filter((g) => state(g) === "late").length,
    soon: v.filter((g) => state(g) === "soon").length, cause: null as string | null }))
    .sort((a, b) => b.late - a.late || b.soon - a.soon || b.n - a.n);
  // Supervisor: exact numbers for the whole district from the server (already sorted: most late work first).
  // Admin: the server keeps these to the supervisor, so the numbers below come from the 500 most urgent tickets.
  const depts = insight ? insight.departments.filter((d) => d.department_id).map((d) => ({
    id: d.department_id!, n: d.open, late: d.late, soon: d.near_deadline, cause: d.main_cause_text })) : listed;
  // Supervisor tiles count non-sensitive tickets (like the late / due-soon numbers); sensitive ones are one separate total.
  const total = insight ? insight.summary.open : open.length;
  const sensitive = insight?.summary.sensitive_open ?? 0;
  const lateNow = insight ? insight.summary.late : late;
  const dueSoon = insight ? insight.summary.near_deadline : soon;
  const partial = !insight && rows.length >= 500;
  const most = Math.max(1, ...depts.map((d) => d.n));

  const at = new Map((spots?.spots ?? []).map((s) => [s.taluka, s]));
  const count = (t: string) => { const s = at.get(t); return !s ? 0 : mode === "all" ? s.open : s.late + s.near_deadline; };
  const onMap = [...at.values()].reduce((a, x) => a + x.open, 0);
  const hides = me.role === "ADMIN"; // the API leaves out small numbers for admins, so a missing taluka is not 0
  const max = Math.max(1, ...[...at.keys()].map(count));
  const fill = (t: string) => RAMP[count(t) ? Math.min(4, Math.max(1, Math.ceil((count(t) / max) * 4))) : 0];
  const ranked = [...at.keys()].sort((a, b) => count(b) - count(a));
  const s = taluka ? at.get(taluka) : null;
  const average = Math.round(onMap / 16);
  return (
    <>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tile value={total} tone="white" label={partial ? tr("open (500 most urgent shown)")
          : sensitive ? tr("open in the district (+{n} sensitive, counted separately)", { n: sensitive }) : tr("open in the district")} />
        <Tile value={lateNow} label={tr("late now")} tone="red" />
        <Tile value={dueSoon} label={tr("due soon")} tone="yellow" />
        <Tile value={depts.filter((d) => d.late).length} label={tr("of {n} departments have late work", { n: depts.length })} tone="wine" />
      </div>
      <section className="card space-y-4" aria-labelledby="cmp-t">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div><h2 id="cmp-t" className="text-2xl font-semibold sm:text-3xl">{tr("Compare the 16 talukas")}</h2>
            <p className="text-muted">{tr("Darker colour means more open complaints. Press a taluka or zoom in.")}</p></div>
          <div className="flex gap-2">
            {(["all", "risk"] as const).map((k) => (
              <button key={k} type="button" aria-pressed={mode === k} onClick={() => setMode(k)}
                      className={`min-h-11 cursor-pointer rounded-xl border px-4 text-sm font-semibold ${mode === k ? "border-ink bg-ink text-white" : "border-gray-400 bg-white"}`}>
                {tr(k === "all" ? "All open" : "Late or due soon")}</button>
            ))}
          </div>
        </div>
        {!spots ? <p>{tr("The map numbers are not available right now.")}</p> : (
          <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
            <NandedMap tone="admin" label={tr("Map comparing the 16 talukas of Nanded district")} fill={fill} value={(t) => (at.has(t) || !hides ? count(t) : "–")} selected={taluka} onSelect={setTaluka}
                       resetText={tr("Show whole district")} legend={<>{tr("Fewer")}<span className="flex">{RAMP.map((c) => <i key={c} className="h-3.5 w-6" style={{ background: c }} />)}</span>{tr("More")}</>} />
            <div className="space-y-2 rounded-3xl bg-brand-100 p-4 lg:max-h-[600px] lg:overflow-y-auto" aria-live="polite">
              {taluka ? (
                <>
                  <h3 className="text-2xl font-semibold">{taluka}</h3>
                  {!s ? <p>{tr("No problem here has enough open complaints to show.")}</p> : (
                    <>
                      {!hides && <p>{s.open === average ? tr("Same as the average taluka") : tr(s.open > average ? "{n} more than the average taluka" : "{n} fewer than the average taluka", { n: Math.abs(s.open - average) })}</p>}
                      <dl className="grid grid-cols-3 gap-2 text-center">
                        {([["open", s.open], ["late", s.late], ["due soon", s.near_deadline]] as const).map(([k, n]) => (
                          <div key={k} className="flex flex-col-reverse rounded-xl bg-white p-2"><dt className="text-sm">{tr(k)}</dt><dd className="text-2xl font-semibold">{n}</dd></div>
                        ))}
                      </dl>
                      <h4 className="pt-2 font-semibold">{tr("Most common problems")}</h4>
                      <ul className="space-y-2">{s.top_problems.map((p) => (
                        <li key={p.problem} className="flex justify-between gap-3 rounded-xl bg-white p-3"><span>{p.problem}</span><b>{p.open}</b></li>))}</ul>
                    </>
                  )}
                </>
              ) : (
                <>
                  <h3 className="text-2xl font-semibold">{tr(mode === "all" ? "All open complaints" : "Late or due soon")}</h3>
                  {ranked.length === 0 && <p>{tr("Nothing to show yet.")}</p>}
                  <ol>{ranked.map((t, i) => (
                    <li key={t}><button type="button" onClick={() => setTaluka(t)} className="flex min-h-11 w-full cursor-pointer items-center gap-3 rounded-lg px-2 text-left hover:bg-white">
                      <span className="w-5 text-sm text-muted">{i + 1}</span>
                      <span className="flex-1">{t}<span className="block h-2 rounded bg-white"><span className="block h-2 rounded bg-brand-600" style={{ width: `${(count(t) / max) * 100}%` }} /></span></span>
                      <b>{count(t)}</b></button></li>))}</ol>
                </>
              )}
            </div>
          </div>
        )}
        <p className="text-sm">{tr("The map shows {a} of {b} open complaints. Sensitive complaints are never on the map.", { a: onMap, b: total })}{hides ? ` ${tr("A problem with fewer than 3 complaints in one taluka is also left out, so no person can be found. The sign – means the numbers there are too small to show.")}` : ""}</p>
      </section>
      <section className="card" aria-labelledby="dep-t">
        <h2 id="dep-t" className="text-2xl font-semibold sm:text-3xl">{tr("Compare the departments")}</h2>
        <p className="text-muted">{tr("The department with the most late work is at the top. Sensitive complaints are not counted here.")}
          {partial ? ` ${tr("Counted from the 500 most urgent tickets.")}` : ""}</p>
        <table className="mt-4 w-full text-left text-sm">
          <thead className="text-muted"><tr><th scope="col" className="py-2">{tr("Department")}</th><th scope="col" className="hidden sm:table-cell">{tr("Open work")}</th>
            <th scope="col" className="px-2">{tr("Open")}</th><th scope="col" className="px-2">{tr("Late")}</th><th scope="col" className="px-2">{tr("Due soon")}</th></tr></thead>
          <tbody>{(all ? depts : depts.slice(0, 8)).map((d) => (
            <tr key={d.id} className="border-t border-gray-200"><th scope="row" className="py-3 text-base">{names.get(d.id) ?? d.id}
              {d.cause && <span className="block text-sm font-normal text-muted">{d.cause}</span>}</th>
              <td className="hidden w-2/5 sm:table-cell"><span className="flex h-4 gap-0.5 overflow-hidden rounded" style={{ width: `${(d.n / most) * 100}%` }} title={tr(d.n === 1 ? "1 complaint" : "{n} complaints", { n: d.n })}>
                <i style={{ flex: d.late, background: "#d8432f" }} /><i style={{ flex: d.soon, background: "#f3b63f" }} /><i style={{ flex: d.n - d.late - d.soon, background: "#e9b9cb" }} /></span></td>
              <td className="px-2">{d.n}</td><td className={`px-2 ${d.late ? "font-bold text-red-700" : ""}`}>{d.late}</td><td className="px-2">{d.soon}</td></tr>))}</tbody>
        </table>
        {!all && depts.length > 8 && <button type="button" className="btn mt-3 w-full bg-brand-50" onClick={() => setAll(true)}>{tr("Show all {n} departments", { n: depts.length })}</button>}
      </section>
    </>
  );
}
