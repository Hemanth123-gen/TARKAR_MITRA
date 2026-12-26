"use client";
import Link from "next/link";
import PriorityBadge from "@/components/officer/PriorityBadge";
import StatusBadge from "@/components/shared/StatusBadge";
import type { StaffView } from "@/types/api";
import { pct, slaText } from "@/utils/format";

export default function QueueTable({ rows, caption, now }: { rows: StaffView[]; caption: string; now: number }) {
  if (rows.length === 0) return <p className="card text-muted">No complaints here.</p>;
  return (
    <div className="table-wrap bg-white">
      <table className="data-table">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Ticket</th>
            <th scope="col">Priority</th>
            <th scope="col">Status</th>
            <th scope="col">Category</th>
            <th scope="col">SLA due</th>
            <th scope="col">Esc.</th>
            <th scope="col">Sentiment</th>
            <th scope="col">AI conf.</th>
            <th scope="col">Gate reason</th>
            <th scope="col">Summary <span className="font-normal">(AI-generated, please check)</span></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((g) => {
            const sla = slaText(g.sla_due_at, now);
            const ticketOnly = g.view_level === "TICKET_ONLY";
            return (
              <tr key={g.grievance_id} className={g.sensitive ? "bg-saffron-50/40" : undefined}>
                <td className="whitespace-nowrap">
                  <Link href={`/complaints/${g.grievance_id}`} className="inline-flex min-h-11 items-center font-mono font-semibold text-brand-700 underline">
                    {g.grievance_id}
                  </Link>
                  {g.sensitive && <span className="ml-1 rounded bg-saffron-100 px-1 text-xs font-semibold text-saffron-700">sensitive</span>}
                  {(g.parent_grievance_id || g.linked_ticket_ids.length > 0) && (
                    <span className="ml-1 rounded bg-blue-50 px-1 text-xs font-semibold text-blue-900">linked</span>
                  )}
                </td>
                <td><PriorityBadge priority={g.priority} /></td>
                <td><StatusBadge status={g.status} staff /></td>
                <td>{g.category ?? g.category_id}<span className="block text-xs text-muted">{g.department_id}</span></td>
                <td className={`whitespace-nowrap ${sla.overdue ? "font-semibold text-red-700" : ""}`}>{sla.text}</td>
                <td>{g.escalation_level > 0 ? <span className="font-semibold text-red-700">{g.escalation_level}</span> : 0}</td>
                <td>{ticketOnly ? "—" : g.sentiment ?? "—"}</td>
                <td>{ticketOnly ? "—" : pct(g.confidence)}</td>
                <td className="text-xs">
                  {ticketOnly ? <span className="text-muted">hidden</span>
                    : g.route_reasons && g.route_reasons.length > 0 ? g.route_reasons.join(", ")
                    : g.route_decision ?? "—"}
                </td>
                <td className="min-w-56">
                  {ticketOnly ? (
                    <span className="text-muted">Ticket only ({g.access_rules.join(", ") || "policy"})</span>
                  ) : g.summary ? (
                    <span>{g.summary}</span>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
