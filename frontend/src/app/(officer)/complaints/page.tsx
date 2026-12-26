"use client";
import { useMemo, useState } from "react";
import QueueTable from "@/components/complaints/QueueTable";
import LoadState from "@/components/shared/LoadState";
import { useLoad } from "@/hooks/useLoad";
import { useNow } from "@/hooks/useNow";
import { listGrievances } from "@/services/complaint.service";
import { ALL_STATUSES } from "@/types/api";

const PAGE = 50;

export default function ComplaintsPage() {
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [q, setQ] = useState("");
  const now = useNow();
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
          <h1 className="text-2xl font-bold">Complaint queue · तक्रारींची यादी</h1>
          <p className="text-sm text-muted">Ordered by SLA due time. What you see is decided per ticket by policy (OPA).</p>
        </div>
        <button type="button" className="btn-secondary btn-sm" onClick={load.reload} disabled={load.loading}>
          {load.loading ? "Loading…" : "Refresh"}
        </button>
      </div>
      <div className="flex flex-wrap gap-3">
        <div>
          <label htmlFor="status" className="field-label text-sm">Status</label>
          <select id="status" className="field" value={status} onChange={(e) => { setStatus(e.target.value); setOffset(0); }}>
            <option value="">All</option>
            {ALL_STATUSES.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
          </select>
        </div>
        <div className="min-w-60 flex-1">
          <label htmlFor="q" className="field-label text-sm">Filter this page</label>
          <input id="q" className="field" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ticket, category, taluka…" />
        </div>
      </div>
      <LoadState {...load}>
        {() => <QueueTable rows={rows} caption="Complaint queue" now={now} />}
      </LoadState>
      <div className="flex items-center gap-3">
        <button type="button" className="btn-secondary btn-sm" disabled={offset === 0 || load.loading}
                onClick={() => setOffset((o) => Math.max(0, o - PAGE))}>← Previous</button>
        <span className="text-sm text-muted" aria-live="polite">
          {load.data ? `Showing ${offset + 1}–${offset + (load.data.length || 0)}` : ""}
        </span>
        <button type="button" className="btn-secondary btn-sm" disabled={(load.data?.length ?? 0) < PAGE || load.loading}
                onClick={() => setOffset((o) => o + PAGE)}>Next →</button>
      </div>
    </div>
  );
}
