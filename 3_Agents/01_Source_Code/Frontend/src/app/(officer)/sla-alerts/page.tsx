"use client";
import Link from "next/link";
import { useState } from "react";
import LoadState from "@/components/shared/LoadState";
import RoleGate from "@/components/shared/RoleGate";
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { errorDetail } from "@/services/api";
import { ackAlert, listAlerts } from "@/services/complaint.service";
import { formatDate } from "@/utils/format";

function SlaAlertsPageInner() {
  const { x } = useStaffText();
  const [openOnly, setOpenOnly] = useState(true);
  const load = useLoad(() => listAlerts(openOnly), String(openOnly));
  const [busy, setBusy] = useState<number | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  async function ack(id: number) {
    setBusy(id);
    setMsg(null);
    try {
      const updated = await ackAlert(id);
      load.setData((rows) => (rows ?? []).map((r) => (r.id === id ? updated : r)).filter((r) => !openOnly || !r.acknowledged_at));
      setMsg(x("Alert {id} acknowledged.", { id }));
    } catch (err) {
      setMsg(errorDetail(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <RoleGate roles={["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"]}>
      {() => (
        <div className="space-y-4">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h1 className="text-2xl font-bold">{x("SLA alerts")}</h1>
              <p className="text-sm text-muted">{x("Warnings before the due time and escalations after it. Acknowledging is recorded in the audit log.")}</p>
              <p className="text-xs text-muted">{x("Deadlines are demo values, not official government time limits.")}</p>
            </div>
            <div className="flex items-center gap-3">
              <label className="flex min-h-11 items-center gap-2">
                <input type="checkbox" className="h-5 w-5 accent-brand-600" checked={openOnly} onChange={(e) => setOpenOnly(e.target.checked)} />
                {x("Open only")}
              </label>
              <button type="button" className="btn-secondary btn-sm" onClick={load.reload} disabled={load.loading}>{x("Refresh")}</button>
            </div>
          </div>
          <p aria-live="polite" className="text-sm font-semibold">{msg}</p>
          <LoadState {...load}>
            {(rows) => rows.length === 0 ? <p className="card text-muted">{x("No alerts.")}</p> : (
              <div className="table-wrap bg-white">
                <table className="data-table">
                  <caption className="sr-only">{x("SLA alerts")}</caption>
                  <thead>
                    <tr><th scope="col">{x("Ticket")}</th><th scope="col">{x("Kind")}</th><th scope="col">{x("Level")}</th><th scope="col">{x("Message")}</th><th scope="col">{x("Raised")}</th><th scope="col">{x("Action")}</th></tr>
                  </thead>
                  <tbody>
                    {rows.map((a) => (
                      <tr key={a.id}>
                        <td><Link href={`/complaints/${a.grievance_id}`} className="font-mono text-brand-700 underline">{a.grievance_id}</Link></td>
                        <td><span className={`rounded px-1 text-xs font-bold ${a.kind.includes("BREACH") ? "bg-red-700 text-white" : "bg-saffron-100 text-saffron-700"}`}>{a.kind}</span></td>
                        <td>{a.level}</td>
                        <td className="min-w-64">{a.message}</td>
                        <td className="whitespace-nowrap">{formatDate(a.created_at)}</td>
                        <td>
                          {a.acknowledged_at ? <span className="text-sm text-muted">{x("Acknowledged {date}", { date: formatDate(a.acknowledged_at) })}</span> : (
                            <button type="button" className="btn-primary btn-sm" disabled={busy === a.id} onClick={() => void ack(a.id)}>
                              {busy === a.id ? "…" : x("Acknowledge")}
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </LoadState>
        </div>
      )}
    </RoleGate>
  );
}

// Load data only after the role check, so other roles never call an endpoint they may not use.
export default function SlaAlertsPage() {
  return <RoleGate roles={["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"]}>{() => <SlaAlertsPageInner />}</RoleGate>;
}
