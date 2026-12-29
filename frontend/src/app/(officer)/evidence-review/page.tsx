"use client";
// Extension 04: doubtful repair evidence waiting for a person. The reviewer sees the photos and the check, and
// accepts it, asks for more evidence, or rejects it. The uploader cannot review their own evidence.
import Link from "next/link";
import { useState } from "react";
import { CheckResult, StaffPhoto, type EvidenceCheck } from "@/components/complaints/EvidencePanel";
import LoadState from "@/components/shared/LoadState";
import RoleGate from "@/components/shared/RoleGate";
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { api, errorDetail } from "@/services/api";

function ReviewCard({ c, onDone }: { c: EvidenceCheck; onDone(): void }) {
  const { x } = useStaffText();
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  async function decide(decision: "ACCEPTED" | "MORE_EVIDENCE" | "REJECTED") {
    setBusy(true); setMsg(null);
    try {
      await api(`/evidence/checks/${c.id}/review`, { method: "POST", auth: "staff", body: { decision, note: note || null } });
      onDone();
    } catch (e) { setMsg(errorDetail(e)); } finally { setBusy(false); }
  }
  return (
    <li className="card space-y-3">
      <p className="font-semibold"><Link href={`/complaints/${c.grievance_id}`} className="font-mono text-brand-700 underline">{c.grievance_id}</Link> · {x("After photo {n}", { n: c.after_photo_id })}</p>
      <div className="max-w-sm"><StaffPhoto id={c.after_photo_id} alt={x("After photo {n}", { n: c.after_photo_id })} /></div>
      <CheckResult c={c} />
      <div className="flex flex-wrap items-center gap-2">
        <input className="field w-64" aria-label={x("Note")} placeholder={x("Note (optional)")} value={note} onChange={(e) => setNote(e.target.value)} />
        <button type="button" className="btn-primary btn-sm" disabled={busy} onClick={() => void decide("ACCEPTED")}>{x("Accept evidence")}</button>
        <button type="button" className="btn-secondary btn-sm" disabled={busy} onClick={() => void decide("MORE_EVIDENCE")}>{x("Ask for more evidence")}</button>
        <button type="button" className="btn-secondary btn-sm" disabled={busy} onClick={() => void decide("REJECTED")}>{x("Reject")}</button>
      </div>
      <p aria-live="polite" className="text-sm font-semibold text-red-700">{msg}</p>
    </li>
  );
}

function ReviewInner() {
  const { x } = useStaffText();
  const load = useLoad(() => api<EvidenceCheck[]>("/evidence/review", { auth: "staff" }), "review");
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{x("Photo review")}</h1>
          <p className="text-sm text-muted">{x("Repair photos the checks could not confirm. A missing time or an unclear photo is a reason to ask for more, not proof of cheating.")}</p>
        </div>
        <button type="button" className="btn-secondary btn-sm" onClick={load.reload} disabled={load.loading}>{x("Refresh")}</button>
      </div>
      <LoadState {...load}>
        {(rows) => rows.length === 0 ? <p className="card text-muted">{x("Nothing to review.")}</p>
          : <ul className="space-y-3">{rows.map((c) => <ReviewCard key={c.id} c={c} onDone={load.reload} />)}</ul>}
      </LoadState>
    </div>
  );
}

export default function EvidenceReviewPage() {
  return <RoleGate roles={["SUPERVISOR"]}>{() => <ReviewInner />}</RoleGate>;
}
