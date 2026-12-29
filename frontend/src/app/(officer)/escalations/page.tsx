"use client";
// Extension 07: cases escalated to the signed-in supervisor / senior officer, and cases that need human intervention.
import Link from "next/link";
import LoadState from "@/components/shared/LoadState";
import RoleGate from "@/components/shared/RoleGate";
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { api } from "@/services/api";
import { formatDate } from "@/utils/format";

interface Escalated {
  grievance_id: string; category_id: string; department_id: string | null; status: string; level: number;
  level_due_at: string | null; needs_human: boolean; mine: boolean; sensitive: boolean; taluka: string | null;
}

function EscalationsInner() {
  const { x, lang } = useStaffText();
  const load = useLoad(() => api<Escalated[]>("/escalations/mine", { auth: "staff" }), "mine");
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{x("Escalated to you")}</h1>
          <p className="text-sm text-muted">{x("Cases moved up to you after a citizen dispute or a missed deadline. Each has a new deadline; if it passes, the case moves up again.")}</p>
        </div>
        <button type="button" className="btn-secondary btn-sm" onClick={load.reload} disabled={load.loading}>{x("Refresh")}</button>
      </div>
      <LoadState {...load}>
        {(rows) => rows.length === 0 ? <p className="card text-muted">{x("Nothing escalated to you.")}</p> : (
          <div className="table-wrap bg-white">
            <table className="data-table">
              <caption className="sr-only">{x("Escalated to you")}</caption>
              <thead>
                <tr><th scope="col">{x("Ticket")}</th><th scope="col">{x("Level")}</th><th scope="col">{x("Department")}</th><th scope="col">{x("Taluka")}</th><th scope="col">{x("Level deadline")}</th><th scope="col">{x("Status")}</th></tr>
              </thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.grievance_id} className={c.needs_human ? "bg-red-50" : undefined}>
                    <td><Link href={`/complaints/${c.grievance_id}`} className="font-mono text-brand-700 underline">{c.grievance_id}</Link>
                      {c.sensitive && <span className="ml-2 rounded bg-brand-50 px-1 text-xs font-bold">{x("Sensitive")}</span>}</td>
                    <td>{c.level}</td>
                    <td>{c.department_id ?? "—"}</td>
                    <td>{c.taluka ?? "—"}</td>
                    <td className="whitespace-nowrap">{c.needs_human ? "—" : c.level_due_at ? formatDate(c.level_due_at, lang) : "—"}</td>
                    <td>{c.needs_human
                      ? <span className="rounded bg-red-700 px-1 text-xs font-bold text-white">{x("Human intervention needed")}</span>
                      : <span className="text-sm">{c.status}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </LoadState>
    </div>
  );
}

export default function EscalationsPage() {
  return <RoleGate roles={["SUPERVISOR"]}>{() => <EscalationsInner />}</RoleGate>;
}
