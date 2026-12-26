"use client";
import Link from "next/link";
import { useState } from "react";
import DuplicatePanel from "@/components/complaints/DuplicatePanel";
import PriorityBadge from "@/components/officer/PriorityBadge";
import AiLabel from "@/components/shared/AiLabel";
import ErrorBox from "@/components/shared/ErrorBox";
import LoadState from "@/components/shared/LoadState";
import StatusBadge from "@/components/shared/StatusBadge";
import { useLoad } from "@/hooks/useLoad";
import { useMe } from "@/hooks/useMe";
import { useNow } from "@/hooks/useNow";
import { ApiError, errorDetail, newIdempotencyKey } from "@/services/api";
import { assignGrievance, changeStatus, getGrievance, getTimeline } from "@/services/complaint.service";
import { MOVES, type Me, type StaffView, type StatusName, type TimelineRow } from "@/types/api";
import { formatDate, pct, slaText } from "@/utils/format";

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-semibold uppercase tracking-wide text-muted">{label}</dt>
      <dd className="mt-0.5">{children ?? "—"}</dd>
    </div>
  );
}

function SimpleRecord({ rec }: { rec: Record<string, unknown> | string }) {
  if (typeof rec === "string") return <span className="font-mono">{rec}</span>;
  const id = (rec.grievance_id ?? rec.id) as string | undefined;
  const entries = Object.entries(rec).filter(([k, v]) => k !== "grievance_id" && v !== null && typeof v !== "object");
  return (
    <span>
      {id && <span className="font-mono font-semibold">{id}</span>}{" "}
      {entries.map(([k, v]) => (
        <span key={k} className="mr-2 text-sm">
          <span className="text-muted">{k.replace(/_/g, " ")}:</span>{" "}
          {typeof v === "number" && v <= 1 && k.includes("similar") ? pct(v) : String(v).slice(0, 200)}
        </span>
      ))}
    </span>
  );
}

function StatusChanger({ g, onChanged, setOptimistic }: {
  g: StaffView; onChanged(msg?: string): void; setOptimistic(s: StatusName | null): void;
}) {
  const options = MOVES[g.status].filter((s) => s !== "CLOSED");
  const [to, setTo] = useState<StatusName | "">(options[0] ?? "");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  // one key per intended change: a retry after a network error re-uses it, so the change is applied only once
  const [idemKey, setIdemKey] = useState(() => newIdempotencyKey());

  async function submit() {
    if (!to || reason.trim().length < 3) {
      setMsg({ ok: false, text: "Choose the new status and write a reason (at least 3 characters)." });
      return;
    }
    setBusy(true);
    setMsg(null);
    setOptimistic(to);
    try {
      const out = await changeStatus(g.grievance_id, to, reason.trim(), g.version, idemKey);
      setReason("");
      setIdemKey(newIdempotencyKey());
      onChanged(`Status changed ${out.from} → ${out.to} (version ${out.version}).`);
    } catch (err) {
      setOptimistic(null);
      if (err instanceof ApiError && err.status === 409) {
        setMsg({ ok: false, text: "Someone else changed this ticket meanwhile. The latest version is loaded — please check and try again." });
        setIdemKey(newIdempotencyKey());
        onChanged();
      } else {
        if (err instanceof ApiError && err.status !== 0) setIdemKey(newIdempotencyKey());
        setMsg({ ok: false, text: errorDetail(err) });
      }
    } finally {
      setBusy(false);
    }
  }

  if (options.length === 0) {
    return <p className="text-sm text-muted">No officer action possible from {g.status}. Closing needs the citizen&apos;s &ldquo;Yes, fixed&rdquo;.</p>;
  }
  return (
    <form className="space-y-3" noValidate onSubmit={(e) => { e.preventDefault(); void submit(); }}>
      <div className="grid gap-3 sm:grid-cols-[200px_1fr]">
        <div>
          <label htmlFor="to-status" className="field-label text-sm">New status</label>
          <select id="to-status" className="field" value={to} onChange={(e) => { setTo(e.target.value as StatusName); setIdemKey(newIdempotencyKey()); }}>
            {options.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="reason" className="field-label text-sm">Reason (recorded in the audit log)</label>
          <input id="reason" className="field" value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />
        </div>
      </div>
      <p className="text-xs text-muted">
        Sent with expected version {g.version} (optimistic lock) and an Idempotency-Key. Closing is only possible after the
        citizen confirms &ldquo;fixed&rdquo;. The policy engine (OPA) makes the final decision.
      </p>
      <button type="submit" className="btn-primary" disabled={busy}>{busy ? "Saving…" : "Change status"}</button>
      {msg && (
        <p role={msg.ok ? "status" : "alert"} className={`rounded-lg p-2 font-semibold ${msg.ok ? "bg-brand-50 text-brand-800" : "bg-red-50 text-red-900"}`}>
          {msg.text}
        </p>
      )}
    </form>
  );
}

function Assigner({ g, me, onChanged }: { g: StaffView; me: Me; onChanged(msg?: string): void }) {
  const [staffId, setStaffId] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const canSelf = me.role === "OFFICER" || me.role === "SENSITIVE_OFFICER";
  const assignable = MOVES[g.status].includes("ASSIGNED");

  async function assign(id: string) {
    if (!/^[0-9a-fA-F-]{36}$/.test(id)) {
      setMsg({ ok: false, text: "Enter the officer's staff ID (36-character UUID)." });
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      const out = await assignGrievance(g.grievance_id, id, g.version);
      onChanged(`Assigned (status ${out.status}, version ${out.version}).`);
    } catch (err) {
      setMsg({ ok: false, text: err instanceof ApiError && err.status === 409
        ? "Someone else changed this ticket meanwhile. Reloaded — please try again." : errorDetail(err) });
      if (err instanceof ApiError && err.status === 409) onChanged();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3">
      <p className="text-sm">
        Currently assigned to: <span className="font-mono">{g.assigned_to ? (g.assigned_to === me.id ? "you" : g.assigned_to) : "nobody"}</span>
      </p>
      {!assignable ? (
        <p className="text-sm text-muted">Assignment is possible from ROUTED, HUMAN REVIEW or REOPENED.</p>
      ) : (
        <div className="flex flex-wrap items-end gap-3">
          {canSelf && (
            <button type="button" className="btn-primary" disabled={busy} onClick={() => void assign(me.id)}>Assign to me</button>
          )}
          <div className="min-w-72 flex-1">
            <label htmlFor="staff-id" className="field-label text-sm">Or assign to officer (staff ID)</label>
            <input id="staff-id" className="field font-mono" value={staffId} maxLength={36} onChange={(e) => setStaffId(e.target.value.trim())} />
          </div>
          <button type="button" className="btn-secondary" disabled={busy || !staffId} onClick={() => void assign(staffId)}>Assign</button>
        </div>
      )}
      {msg && (
        <p role={msg.ok ? "status" : "alert"} className={`rounded-lg p-2 font-semibold ${msg.ok ? "bg-brand-50 text-brand-800" : "bg-red-50 text-red-900"}`}>
          {msg.text}
        </p>
      )}
    </div>
  );
}

function Timeline({ rows }: { rows: TimelineRow[] }) {
  return (
    <ol className="space-y-3 border-l-4 border-brand-100 pl-4">
      {rows.map((r, i) => (
        <li key={i}>
          <p className="font-semibold">
            {r.from ? `${r.from.replace(/_/g, " ")} → ` : ""}{r.to.replace(/_/g, " ")}
            <span className="ml-2 rounded bg-gray-100 px-1 text-xs font-normal">{r.actor_type}</span>
          </p>
          <p className="text-sm text-muted">{formatDate(r.at)}</p>
          {r.reason && <p className="text-sm">{r.reason}</p>}
          {r.rules && r.rules.length > 0 && <p className="text-xs text-muted">Rules: {r.rules.join(", ")}</p>}
        </li>
      ))}
    </ol>
  );
}

export default function ComplaintDetail({ id }: { id: string }) {
  const me = useMe();
  const now = useNow();
  const [optimistic, setOptimistic] = useState<StatusName | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  const load = useLoad(async () => {
    const [g, timeline] = await Promise.all([getGrievance(id), getTimeline(id).catch(() => [] as TimelineRow[])]);
    return { g, timeline };
  }, id);

  return (
    <LoadState {...load}>
      {({ g, timeline }) => {
        const full = g.view_level !== "TICKET_ONLY";
        const sla = slaText(g.sla_due_at, now);
        const caseworker = me && me.role !== "ADMIN" && me.role !== "AI_SYSTEM";
        const reloadAll = (msg?: string) => {
          setFlash(msg ?? null);
          load.reload();
        };
        return (
          <div className="space-y-5">
            <div className="card space-y-3">
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="font-mono text-2xl font-bold">{g.grievance_id}</h1>
                <PriorityBadge priority={g.priority} />
                <StatusBadge status={optimistic ?? g.status} staff />
                {optimistic && optimistic !== g.status && <span className="text-sm text-muted" aria-live="polite">(saving…)</span>}
                {g.sensitive && <span className="rounded bg-saffron-100 px-2 py-0.5 text-sm font-semibold text-saffron-700">Sensitive</span>}
                <span className="rounded bg-gray-100 px-2 py-0.5 text-sm">View: {g.view_level.replace(/_/g, " ")}</span>
              </div>
              <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <Field label="Category">{g.category ?? g.category_id}{g.subcategory ? ` — ${g.subcategory}` : ""}</Field>
                <Field label="Department">{g.department_id}</Field>
                <Field label="SLA due"><span className={sla.overdue ? "font-semibold text-red-700" : ""}>{formatDate(g.sla_due_at)} ({sla.text})</span></Field>
                <Field label="Escalation level">{g.escalation_level}</Field>
                {full && <Field label="Taluka / locality">{[g.taluka, g.locality].filter(Boolean).join(" / ") || "—"}</Field>}
                {full && <Field label="Language / channel">{g.language} / {g.channel}</Field>}
                {full && <Field label="Submitted">{formatDate(g.created_at)}</Field>}
                <Field label="Version">{g.version}</Field>
              </dl>
              {g.access_rules.length > 0 && <p className="text-xs text-muted">Access rules: {g.access_rules.join(", ")}</p>}
            </div>

            {!full && (
              <p className="card text-muted">
                Ticket-only view: complaint text and personal details are hidden for your role by policy ({g.access_rules.join(", ") || "OPA"}).
              </p>
            )}

            {full && (
              <section className="card space-y-3" aria-labelledby="text-h">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 id="text-h" className="text-lg font-bold">Complaint</h2>
                  <span className="rounded bg-gray-100 px-2 py-0.5 text-sm">
                    {g.view_level === "FULL" ? "Full text" : "Identity masked"}
                  </span>
                </div>
                <p className="whitespace-pre-wrap rounded-lg bg-gray-50 p-3" lang={g.language}>{g.complaint_text}</p>
                {g.summary && (
                  <div>
                    <div className="mb-1 flex items-center gap-2"><span className="font-semibold">Summary</span><AiLabel text={g.ai_label ?? "AI-generated, please check"} /></div>
                    <p>{g.summary}</p>
                  </div>
                )}
                {g.complainant && (
                  <p className="text-sm">Complainant: <strong>{g.complainant.name ?? "—"}</strong> · Mobile: <span className="font-mono">{g.complainant.mobile}</span></p>
                )}
              </section>
            )}

            {full && (
              <section className="card space-y-3" aria-labelledby="ai-h">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 id="ai-h" className="text-lg font-bold">Agent evidence</h2>
                  <AiLabel text="AI-generated, please check" />
                </div>
                <p className="text-sm text-muted">The AI only gives evidence. The route was decided by policy (OPA {g.policy_version ?? ""}).</p>
                <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <Field label="Route decision">{g.route_decision ?? "—"}</Field>
                  <Field label="Gate reasons">{g.route_reasons?.length ? g.route_reasons.join(", ") : "none"}</Field>
                  <Field label="Confidence">{pct(g.confidence)}</Field>
                  <Field label="LLM confidence">{pct(g.llm_confidence)}</Field>
                  <Field label="Similar-case agreement">{pct(g.rag_agreement)}</Field>
                  <Field label="Keyword fit">{pct(g.keyword_fit)}</Field>
                  <Field label="Sentiment">{g.sentiment ?? "—"}</Field>
                  <Field label="Priority score">{g.priority_score ?? "—"}</Field>
                  <Field label="Delay risk">{pct(g.delay_risk)}{g.delay_risk_basis ? ` (${g.delay_risk_basis})` : ""}</Field>
                  <Field label="Recurring problem">{g.recurrence ? "Yes" : "No"}</Field>
                  <Field label="Danger words">{g.danger_words?.length ? g.danger_words.join(", ") : "none"}</Field>
                  {g.trace_url && (
                    <Field label="AI trace">
                      <a href={g.trace_url} target="_blank" rel="noopener noreferrer" className="text-brand-700 underline">
                        Open in Langfuse{g.trace_public ? " (public demo trace)" : " (login needed)"}
                      </a>
                    </Field>
                  )}
                </dl>
                <div>
                  <h3 className="font-semibold">Similar past cases</h3>
                  {g.similar_cases?.length ? (
                    <ul className="mt-1 space-y-1">
                      {g.similar_cases.slice(0, 8).map((c, i) => <li key={i} className="rounded bg-gray-50 p-2"><SimpleRecord rec={c} /></li>)}
                    </ul>
                  ) : <p className="text-sm text-muted">None found.</p>}
                </div>
              </section>
            )}

            {(g.parent_grievance_id || g.linked_ticket_ids.length > 0) && (
              <section className="card" aria-labelledby="linked-h">
                <h2 id="linked-h" className="text-lg font-bold">Linked tickets (one complaint, several departments)</h2>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {g.parent_grievance_id && (
                    <li><Link className="btn-secondary btn-sm font-mono" href={`/complaints/${g.parent_grievance_id}`}>{g.parent_grievance_id} (main)</Link></li>
                  )}
                  {g.linked_ticket_ids.filter((x) => x !== g.parent_grievance_id).map((x) => (
                    <li key={x}><Link className="btn-secondary btn-sm font-mono" href={`/complaints/${x}`}>{x}</Link></li>
                  ))}
                </ul>
              </section>
            )}

            {full && <DuplicatePanel g={g} canDecide={!!caseworker} />}

            {caseworker && me && (
              <section className="card space-y-4" aria-labelledby="act-h">
                <h2 id="act-h" className="text-lg font-bold">Actions</h2>
                {flash && <p role="status" className="rounded-lg bg-brand-50 p-2 font-semibold text-brand-800">✓ {flash}</p>}
                <StatusChanger key={`${g.status}-${g.version}`} g={g} onChanged={reloadAll} setOptimistic={setOptimistic} />
                <hr className="border-gray-200" />
                <h3 className="font-semibold">Assignment</h3>
                <Assigner key={`a-${g.version}`} g={g} me={me} onChanged={reloadAll} />
              </section>
            )}
            {me?.role === "ADMIN" && (
              <p className="card text-sm text-muted">Administrators do not do casework (policy T-ADMIN-NO-CASEWORK).</p>
            )}

            <section className="card" aria-labelledby="tl-h">
              <h2 id="tl-h" className="mb-3 text-lg font-bold">Timeline</h2>
              {timeline.length ? <Timeline rows={timeline} /> : <ErrorBox message="No timeline available." />}
            </section>
          </div>
        );
      }}
    </LoadState>
  );
}
