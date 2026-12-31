"use client";
// Extension 06: problems that came back in the same place after a repair, with case IDs, dates, uncertainty and a
// proposed preventive inspection the officer accepts or dismisses. For contrast: many reports that were ONE incident.
import { useState } from "react";
import LoadState from "@/components/shared/LoadState";
import RoleGate from "@/components/shared/RoleGate";
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { api, errorDetail } from "@/services/api";

interface Incident { category_id: string; problem: string; reports: number; first_reported: string; repaired: string | null; case_ids: string[] }
interface Spot {
  key: string; place: string; taluka: string; problems: string[]; came_back: number; strength: "weak" | "stronger";
  incidents: Incident[]; related_incidents: Incident[]; evidence: string[]; possible_cause: string; uncertainty: string[];
  proposed_action: string; departments: string[]; review: { decision: "ACCEPTED" | "DISMISSED"; note: string | null; at: string } | null;
}
interface Recurring {
  rules: { one_incident_within_hours: number; min_gap_days: number; lookback_days: number };
  recurring: Spot[]; one_incident_many_reports: { place: string; incident: Incident; why_not_recurring: string }[];
}

function IncidentLine({ i }: { i: Incident }) {
  const { x } = useStaffText();
  return (
    <li>
      <b>{i.first_reported}</b> · {i.problem} · {x("{n} report(s)", { n: i.reports })} · <span className="font-mono">{i.case_ids.join(", ")}</span>
      {i.repaired ? ` · ${x("repaired {d}", { d: i.repaired })}` : ` · ${x("not repaired yet")}`}
    </li>
  );
}

function SpotCard({ spot, onDecided }: { spot: Spot; onDecided(): void }) {
  const { x } = useStaffText();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  async function decide(decision: "ACCEPTED" | "DISMISSED") {
    setBusy(true); setMsg(null);
    try {
      await api(`/insights/recurring/${spot.key}/review`, { method: "POST", auth: "staff", body: { decision, note: note || null } });
      onDecided();
    } catch (e) { setMsg(errorDetail(e)); } finally { setBusy(false); }
  }
  return (
    <li className="card space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-bold">{spot.place}</h2>
        <span className={`rounded px-2 py-0.5 text-xs font-bold ${spot.strength === "stronger" ? "bg-red-700 text-white" : "bg-saffron-100 text-saffron-800"}`}>
          {x(spot.strength === "stronger" ? "Came back {n} times" : "Came back once", { n: spot.came_back })}
        </span>
      </div>
      <div><p className="font-semibold">{x("Separate incidents (each after an earlier repair)")}</p><ol className="ml-5 list-decimal text-sm">{spot.incidents.map((i) => <IncidentLine key={i.case_ids[0]} i={i} />)}</ol></div>
      {spot.related_incidents.length > 0 && <div><p className="font-semibold">{x("Related problems in the same place")}</p><ul className="ml-5 list-disc text-sm">{spot.related_incidents.map((i) => <IncidentLine key={i.case_ids[0]} i={i} />)}</ul></div>}
      <ul className="ml-5 list-disc text-sm">{spot.evidence.map((e) => <li key={e}>{e}</li>)}</ul>
      <p><span className="font-semibold">{x("Possible cause (not proven)")}:</span> {spot.possible_cause}</p>
      <details className="text-sm"><summary className="cursor-pointer font-semibold">{x("What is uncertain")}</summary><ul className="ml-5 list-disc">{spot.uncertainty.map((u) => <li key={u}>{u}</li>)}</ul></details>
      <div className="rounded-lg bg-brand-50 p-3">
        <p><span className="font-semibold">{x("Proposed for your review")}:</span> {spot.proposed_action}</p>
        {spot.review ? (
          <p className="mt-1 font-semibold">{x(spot.review.decision === "ACCEPTED" ? "Inspection accepted" : "Dismissed")}{spot.review.note ? ` — ${spot.review.note}` : ""}</p>
        ) : (
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <input className="field w-64" aria-label={x("Note")} placeholder={x("Note (optional)")} value={note} onChange={(e) => setNote(e.target.value)} />
            <button type="button" className="btn-primary btn-sm" disabled={busy} onClick={() => void decide("ACCEPTED")}>{x("Accept inspection")}</button>
            <button type="button" className="btn-secondary btn-sm" disabled={busy} onClick={() => void decide("DISMISSED")}>{x("Dismiss")}</button>
          </div>
        )}
        <p aria-live="polite" className="text-sm font-semibold">{msg}</p>
      </div>
    </li>
  );
}

function RecurringInner() {
  const { x } = useStaffText();
  const load = useLoad(() => api<Recurring>("/insights/recurring", { auth: "staff" }), "recurring");
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{x("Recurring problems")}</h1>
          <p className="text-sm text-muted">{x("A problem counts as recurring only when a new incident appears in the same place after the earlier one was repaired. Many reports within a few hours are one incident.")}</p>
        </div>
        <button type="button" className="btn-secondary btn-sm" onClick={load.reload} disabled={load.loading}>{x("Refresh")}</button>
      </div>
      <LoadState {...load}>
        {(d) => (
          <>
            <p className="text-sm">{x("Rules: reports within {h} h = one incident; a new incident at least {g} days later and after a repair = came back; last {l} days.", { h: d.rules.one_incident_within_hours, g: d.rules.min_gap_days, l: d.rules.lookback_days })}</p>
            {d.recurring.length === 0 ? <p className="card text-muted">{x("No recurring problems found.")}</p>
              : <ul className="space-y-3">{d.recurring.map((s) => <SpotCard key={s.key} spot={s} onDecided={load.reload} />)}</ul>}
            {d.one_incident_many_reports.length > 0 && (
              <section className="card space-y-2">
                <h2 className="text-lg font-bold">{x("Many reports, one incident (not recurring)")}</h2>
                <ul className="space-y-1 text-sm">{d.one_incident_many_reports.map((s) => (
                  <li key={s.incident.case_ids[0]}><b>{s.place}</b>: <span className="font-mono">{s.incident.case_ids.join(", ")}</span> — {s.why_not_recurring}</li>
                ))}</ul>
              </section>
            )}
          </>
        )}
      </LoadState>
    </div>
  );
}

export default function RecurringPage() {
  return <RoleGate roles={["OFFICER", "SUPERVISOR"]}>{() => <RecurringInner />}</RoleGate>;
}
