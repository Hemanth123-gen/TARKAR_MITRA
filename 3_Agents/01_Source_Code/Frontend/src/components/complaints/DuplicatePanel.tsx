"use client";
import Link from "next/link";
import { useState } from "react";
import AiLabel from "@/components/shared/AiLabel";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import StatusBadge from "@/components/shared/StatusBadge";
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { errorDetail } from "@/services/api";
import { decideIncident, getDuplicates, getIncident } from "@/services/complaint.service";
import type { IncidentGroup, StaffView } from "@/types/api";
import { pct } from "@/utils/format";

function candidateId(c: Record<string, unknown> | string): string {
  return typeof c === "string" ? c : String(c.grievance_id ?? "");
}

function GroupBox({ groupId, canDecide }: { groupId: number; canDecide: boolean }) {
  const { x } = useStaffText();
  const [group, setGroup] = useState<IncidentGroup | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  async function open() {
    setBusy(true);
    setMsg(null);
    try {
      setGroup(await getIncident(groupId));
    } catch (err) {
      setMsg({ ok: false, text: errorDetail(err) });
    } finally {
      setBusy(false);
    }
  }

  async function decide(confirm: boolean) {
    setBusy(true);
    setMsg(null);
    try {
      const out = await decideIncident(groupId, confirm, note.trim() || undefined);
      setMsg({ ok: true, text: x("{result}: {ids}. Tickets are never merged.", { result: out.status === "CONFIRMED" ? x("Confirmed as the same incident") : x("Marked as different"), ids: out.decided.join(", ") }) });
      setGroup(await getIncident(groupId));
    } catch (err) {
      setMsg({ ok: false, text: errorDetail(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-lg border border-gray-200 p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-semibold">{x("Incident group #{id}", { id: groupId })}</span>
        {!group && <button type="button" className="btn-secondary btn-sm" onClick={() => void open()} disabled={busy}>{x("Show group")}</button>}
      </div>
      {busy && !group && <Spinner label={x("Loading group…")} />}
      {group && (
        <div className="mt-2 space-y-2">
          <p className="text-sm">{x("Status:")} <strong>{group.status}</strong> · {group.category_id} · {group.taluka ?? "—"} · {x("waiting for decision:")} {group.pending_suggestions}
            {group.hidden_members > 0 && ` · ${x("{n} ticket(s) hidden for your role", { n: group.hidden_members })}`}</p>
          <ul className="space-y-1">
            {group.members.map((m) => (
              <li key={m.grievance_id} className="flex flex-wrap items-center gap-2 text-sm">
                <Link href={`/complaints/${m.grievance_id}`} className="font-mono text-brand-700 underline">{m.grievance_id}</Link>
                <StatusBadge status={m.status} staff />
                <span className="rounded bg-gray-100 px-1 text-xs">{m.member_status}</span>
                {m.summary && <span className="text-muted">{m.summary}</span>}
              </li>
            ))}
          </ul>
          {canDecide && group.pending_suggestions > 0 && (
            <div className="space-y-2">
              <label htmlFor={`note-${groupId}`} className="field-label text-sm">{x("Note (optional)")}</label>
              <input id={`note-${groupId}`} className="field" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} />
              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn-primary btn-sm" disabled={busy} onClick={() => void decide(true)}>{x("Same incident")}</button>
                <button type="button" className="btn-secondary btn-sm" disabled={busy} onClick={() => void decide(false)}>{x("Not the same")}</button>
              </div>
            </div>
          )}
        </div>
      )}
      {msg && <p role={msg.ok ? "status" : "alert"} className={`mt-2 rounded p-2 text-sm font-semibold ${msg.ok ? "bg-brand-50 text-brand-800" : "bg-red-50 text-red-900"}`}>{msg.text}</p>}
    </div>
  );
}

export default function DuplicatePanel({ g, canDecide }: { g: StaffView; canDecide: boolean }) {
  const { x } = useStaffText();
  const load = useLoad(() => getDuplicates(g.grievance_id), `${g.grievance_id}:${g.version}`);
  return (
    <section className="card space-y-3" aria-labelledby={`dup-${g.grievance_id}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h2 id={`dup-${g.grievance_id}`} className="text-lg font-bold">{x("Possible duplicates")}</h2>
        <AiLabel text={x("AI-suggested, officer decides")} />
      </div>
      {load.loading && !load.data && <Spinner label={x("Loading…")} />}
      {load.error && !load.data ? <ErrorBox message={errorDetail(load.error)} onRetry={load.reload} /> : null}
      {load.data && (
        <>
          {load.data.candidates?.length ? (
            <ul className="space-y-1">
              {load.data.candidates.map((c, i) => {
                const id = candidateId(c);
                const sim = typeof c === "object" && typeof c.similarity === "number" ? c.similarity : null;
                const band = typeof c === "object" && typeof c.band === "string" ? c.band : null;
                return (
                  <li key={`${id}-${i}`} className="text-sm">
                    {id ? <Link href={`/complaints/${id}`} className="font-mono text-brand-700 underline">{id}</Link> : "—"}
                    {sim !== null && <span className="ml-2">{x("similarity {p}", { p: pct(sim) })}</span>}
                    {band && <span className="ml-2 rounded bg-gray-100 px-1 text-xs">{band}</span>}
                  </li>
                );
              })}
            </ul>
          ) : <p className="text-sm text-muted">{x("No duplicate candidates.")}</p>}
          {load.data.groups.map((gr) => <GroupBox key={gr.group_id} groupId={gr.group_id} canDecide={canDecide} />)}
        </>
      )}
    </section>
  );
}
