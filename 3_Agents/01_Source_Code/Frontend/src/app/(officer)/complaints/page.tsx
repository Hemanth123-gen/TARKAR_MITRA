"use client";
import { useMemo, useState } from "react";
import QueueTable from "@/components/complaints/QueueTable";
import LoadState from "@/components/shared/LoadState";
import { useLoad } from "@/hooks/useLoad";
import { useNow } from "@/hooks/useNow";
import { useStaffText } from "@/lib/staff-text";
import { listGrievances } from "@/services/complaint.service";
import { ALL_STATUSES } from "@/types/api";

const PAGE = 50;

export default function ComplaintsPage() {
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [q, setQ] = useState("");
  const now = useNow();
  const { x } = useStaffText();
  const load = useLoad(() => listGrievances({ status: status || undefined, limit: PAGE, offset }), `${status}:${offset}`);
  const rows = useMemo(() => {
    const s = q.trim().toLowerCase();
    const all = load.data ?? [];
    if (!s) return all;
    return all.filter((g) => [g.grievance_id, g.category, g.summary, g.taluka, g.locality, g.department_id]
      .some((v) => (v ?? "").toLowerCase().includes(s)));
  }, [load.data, q]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{x("Complaint queue")}</h1>
          <p className="text-sm text-muted">{x("Ordered by SLA due time. What you see is decided per ticket by policy (OPA).")}</p>
        </div>
        <button type="button" className="btn-secondary btn-sm" onClick={load.reload} disabled={load.loading}>
          {load.loading ? x("Loading…") : x("Refresh")}
        </button>
      </div>
      <div className="flex flex-wrap gap-3">
        <div>
          <label htmlFor="status" className="field-label text-sm">{x("Status")}</label>
          <select id="status" className="field" value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
            <option value="">{x("All")}</option>
            {ALL_STATUSES.map((s) => <option key={s} value={s}>{x(s.replace(/_/g, " "))}</option>)}
          </select>
        </div>
        <div className="min-w-60 flex-1">
          <label htmlFor="q" className="field-label text-sm">{x("Filter this page")}</label>
          <input id="q" className="field" value={q} onChange={(e) => setQ(e.target.value)} placeholder={x("Ticket, category, taluka…")} />
        </div>
      </div>
      <LoadState {...load}>
        {() => <QueueTable rows={rows} caption={x("Complaint queue")} now={now} />}
      </LoadState>
      <div className="flex items-center gap-3">
        <button type="button" className="btn-secondary btn-sm" disabled={offset === 0 || load.loading}
                onClick={() => setOffset((o) => Math.max(0, o - PAGE))}>{x("← Previous")}</button>
        <span className="text-sm text-muted" aria-live="polite">
          {load.data ? x("Showing {from}–{to}", { from: offset + 1, to: offset + (load.data.length || 0) }) : ""}
        </span>
        <button type="button" className="btn-secondary btn-sm" disabled={(load.data?.length ?? 0) < PAGE || load.loading}
                onClick={() => setOffset((o) => o + PAGE)}>{x("Next →")}</button>
      </div>
    </div>
  );
}
