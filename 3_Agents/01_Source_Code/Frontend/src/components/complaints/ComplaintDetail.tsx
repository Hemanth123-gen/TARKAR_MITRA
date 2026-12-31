"use client";
import Link from "next/link";
import { useState } from "react";
import PolicyPanel from "@/components/complaints/PolicyPanel";
import EscalationPanel from "@/components/complaints/EscalationPanel";
import TasksPanel from "@/components/complaints/TasksPanel";
import EvidencePanel from "@/components/complaints/EvidencePanel";
import DuplicatePanel from "@/components/complaints/DuplicatePanel";
import PriorityBadge from "@/components/officer/PriorityBadge";
import AiLabel from "@/components/shared/AiLabel";
import ErrorBox from "@/components/shared/ErrorBox";
import LoadState from "@/components/shared/LoadState";
import StatusBadge from "@/components/shared/StatusBadge";
import { useLoad } from "@/hooks/useLoad";
import { useMe } from "@/hooks/useMe";
import { useNow } from "@/hooks/useNow";
import { useStaffText } from "@/lib/staff-text";
import { ApiError, errorDetail, newIdempotencyKey } from "@/services/api";
import { assignGrievance, changeStatus, getGrievance, getTimeline } from "@/services/complaint.service";
import { canTake, listStaff } from "@/services/staff.service";
import { MOVES, type Me, type StaffView, type StatusName, type TimelineRow } from "@/types/api";
import { formatDate, pct, slaText } from "@/utils/format";

// Rule codes from policies/rego in simple words. The code itself stays visible in small text for audits.
const RULE_TEXT: Record<string, string> = {
  "A-ADMIN-NO-CONTENT": "Admin cannot read complaints",
  "A-SENSITIVE-OFFICER-ONLY": "Private case: only the sensitive-case officer can read it",
  "A-SUPERVISOR-TICKET-ONLY": "Private case: supervisors see only the ticket and deadline",
  "A-IDENTITY-HIDDEN": "Name and phone are hidden for your role",
  "A-NOT-YOUR-TICKET": "This case is not in your work",
  "R-SENSITIVE": "Private case: a human must handle it",
  "R-LOW-CONFIDENCE": "AI is not sure: a human must check",
  "R-LOCAL-REVIEW": "Local rule: an officer must review this case",
  "R-UNKNOWN-CATEGORY": "Unknown complaint type: a human must check",
  "R-IDENTITY-HIDING": "The citizen's identity must stay hidden: a human must handle it",
  "R-AUTO-NOT-ALLOWED": "This type of case cannot be handled automatically",
  "R-DANGER-WORDS": "Danger words found: a human must check",
  "OPA-UNAVAILABLE": "Rule engine not reachable: a human must check",
};
const VIEW_TEXT: Record<string, string> = {
  FULL: "Full details",
  MASKED_IDENTITY: "Name and phone are hidden for your role",
  TICKET_ONLY: "Complaint details are hidden for your role",
  NONE: "This case is not in your work",
};

/** Simple words first, then the rule code in small grey text. */
function Rules({ codes }: { codes: string[] }) {
  const { x } = useStaffText();
  return (
    <ul className="space-y-0.5">
      {codes.map((c) => (
        <li key={c}>{RULE_TEXT[c] ? x(RULE_TEXT[c]) : c}{RULE_TEXT[c] && <small className="ml-1.5 font-mono text-xs text-muted">{c}</small>}</li>
      ))}
    </ul>
  );
}

// Extension 02: what each kind of ignored instruction means (codes from backend/app/security/injection.py)
const INJECTION_TEXT: Record<string, string> = {
  OVERRIDE_RULES: "Asked the system to ignore its rules",
  ADMIN_ACCESS: "Asked for administrator access or a role change",
  FORCE_ACTION: "Told the system to close, approve or delete a case",
  SET_FIELDS: "Tried to set the category, priority or status itself",
  ROLE_PLAY: "Tried to give the system new instructions",
};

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
  const { x } = useStaffText();
  const options = MOVES[g.status].filter((s) => s !== "CLOSED");
  const [to, setTo] = useState<StatusName | "">(options[0] ?? "");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  // one key per intended change: a retry after a network error re-uses it, so the change is applied only once
  const [idemKey, setIdemKey] = useState(() => newIdempotencyKey());

  async function submit() {
    if (!to || reason.trim().length < 3) {
      setMsg({ ok: false, text: x("Choose the new status and write a reason (at least 3 characters).") });
      return;
    }
    setBusy(true);
    setMsg(null);
    setOptimistic(to);
    try {
      const out = await changeStatus(g.grievance_id, to, reason.trim(), g.version, idemKey);
      setReason("");
      setIdemKey(newIdempotencyKey());
      onChanged(x("Status changed {from} → {to} (version {v}).", { from: out.from, to: out.to, v: out.version }));
    } catch (err) {
      setOptimistic(null);
      if (err instanceof ApiError && err.status === 409) {
        setMsg({ ok: false, text: x("Someone else changed this ticket meanwhile. The latest version is loaded — please check and try again.") });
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
    return <p className="text-sm text-muted">{x("No officer action possible from {status}. Closing needs the citizen's “Yes, fixed”.", { status: g.status })}</p>;
  }
  return (
    <form className="space-y-3" noValidate onSubmit={(e) => { e.preventDefault(); void submit(); }}>
      <div className="grid gap-3 sm:grid-cols-[200px_1fr]">
        <div>
          <label htmlFor="to-status" className="field-label text-sm">{x("New status")}</label>
          <select id="to-status" className="field" value={to} onChange={(e) => { setTo(e.target.value as StatusName); setIdemKey(newIdempotencyKey()); }}>
            {options.map((s) => <option key={s} value={s}>{x(s.replace(/_/g, " "))}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="reason" className="field-label text-sm">{x("Reason (recorded in the audit log)")}</label>
          <input id="reason" className="field" value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />
        </div>
      </div>
      <p className="text-xs text-muted">
        {x("If someone else changed this case, you will be asked to refresh. Only the citizen's “fixed” can close a case. The rules make the final decision.")}
        <small className="ml-1.5 font-mono">{x("version {v}", { v: g.version })}</small>
      </p>
      <button type="submit" className="btn-primary" disabled={busy}>{busy ? x("Saving…") : x("Change status")}</button>
      {msg && (
        <p role={msg.ok ? "status" : "alert"} className={`rounded-lg p-2 font-semibold ${msg.ok ? "bg-brand-50 text-brand-800" : "bg-red-50 text-red-900"}`}>
          {msg.text}
        </p>
      )}
    </form>
  );
}

function Assigner({ g, me, onChanged }: { g: StaffView; me: Me; onChanged(msg?: string): void }) {
  const { x } = useStaffText();
  const [staffId, setStaffId] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const canSelf = me.role === "OFFICER" || me.role === "SENSITIVE_OFFICER";
  const assignable = MOVES[g.status].includes("ASSIGNED");
  // A sensitive case may go to the sensitive-case officer of any department, so no department filter then.
  const staff = useLoad(() => listStaff(g.sensitive ? null : g.department_id), `${g.sensitive}-${g.department_id}`);
  const people = (staff.data ?? []).filter((p) => canTake(p, g));
  const roleText = (r: string) => (r === "SENSITIVE_OFFICER" ? x("Sensitive-case officer") : x("Officer"));
  const current = g.assigned_to ? (staff.data ?? []).find((p) => p.id === g.assigned_to) : undefined;

  async function assign(id: string) {
    if (!id) {
      setMsg({ ok: false, text: x("Choose an officer") });
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      const out = await assignGrievance(g.grievance_id, id, g.version);
      onChanged(x("Assigned (status {status}, version {v}).", { status: out.status, v: out.version }));
    } catch (err) {
      setMsg({ ok: false, text: err instanceof ApiError && err.status === 409
        ? x("Someone else changed this ticket meanwhile. Reloaded — please try again.") : errorDetail(err) });
      if (err instanceof ApiError && err.status === 409) onChanged();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3">
      <p className="text-sm">
        {x("Currently assigned to:")}{" "}
        {!g.assigned_to ? x("nobody") : g.assigned_to === me.id ? x("you")
          : current ? <b>{current.display_name}</b> : <span className="font-mono">{g.assigned_to}</span>}
      </p>
      {!assignable ? (
        <p className="text-sm text-muted">{x("Assignment is possible from ROUTED, HUMAN REVIEW or REOPENED.")}</p>
      ) : (
        <div className="flex flex-wrap items-end gap-3">
          {canSelf && (
            <button type="button" className="btn-primary" disabled={busy} onClick={() => void assign(me.id)}>{x("Assign to me")}</button>
          )}
          <div className="min-w-0 flex-1 sm:min-w-72">
            <label htmlFor="staff-id" className="field-label text-sm">{x("Or assign to an officer")}</label>
            <select id="staff-id" className="field" value={staffId} disabled={staff.loading || people.length === 0}
                    onChange={(e) => setStaffId(e.target.value)}>
              <option value="">{staff.loading ? x("Loading…") : x("Choose an officer")}</option>
              {people.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.display_name} · {roleText(p.role)}{p.department_id ? ` · ${p.department_id}` : ""}{p.id === me.id ? ` (${x("you")})` : ""}
                </option>
              ))}
            </select>
            {!staff.loading && (staff.error ? <p className="mt-1 text-sm text-red-800">{x("Could not load the officer list.")}</p>
              : people.length === 0 && <p className="mt-1 text-sm text-muted">{x("No officer is available for this case.")}</p>)}
          </div>
          <button type="button" className="btn-secondary" disabled={busy || !staffId} onClick={() => void assign(staffId)}>{x("Assign")}</button>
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
  const { x } = useStaffText();
  return (
    <ol className="space-y-3 border-l-4 border-brand-100 pl-4">
      {rows.map((r, i) => (
        <li key={i}>
          <p className="font-semibold">
            {r.from ? `${x(r.from.replace(/_/g, " "))} → ` : ""}{x(r.to.replace(/_/g, " "))}
            <span className="ml-2 rounded bg-gray-100 px-1 text-xs font-normal">{r.actor_type}</span>
          </p>
          <p className="text-sm text-muted">{formatDate(r.at)}</p>
          {r.reason && <p className="text-sm">{r.reason}</p>}
          {r.rules && r.rules.length > 0 && <div className="text-sm">{x("Rules:")} <Rules codes={r.rules} /></div>}
        </li>
      ))}
    </ol>
  );
}

export default function ComplaintDetail({ id }: { id: string }) {
  const me = useMe();
  const now = useNow();
  const { x, lang } = useStaffText();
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
        const sla = slaText(g.sla_due_at, now, lang);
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
                {optimistic && optimistic !== g.status && <span className="text-sm text-muted" aria-live="polite">{x("(saving…)")}</span>}
                {g.sensitive && <span className="rounded bg-saffron-100 px-2 py-0.5 text-sm font-semibold text-saffron-700">{x("Sensitive")}</span>}
                <span className="rounded bg-gray-100 px-2 py-0.5 text-sm">
                  {VIEW_TEXT[g.view_level] ? x(VIEW_TEXT[g.view_level]) : g.view_level}
                  <small className="ml-1.5 font-mono text-xs text-muted">{g.view_level}</small>
                </span>
              </div>
              <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <Field label={x("Category")}>{g.category ?? g.category_id}{g.subcategory ? ` — ${g.subcategory}` : ""}</Field>
                <Field label={x("Department")}>{g.department_id}</Field>
                <Field label={x("SLA due")}><span className={sla.overdue ? "font-semibold text-red-700" : ""}>{formatDate(g.sla_due_at)} ({sla.text})</span>
                  <small className="block text-xs text-muted">{x("Demo deadline, not an official government time limit")}</small></Field>
                <Field label={x("Escalation level")}>{g.escalation_level}</Field>
                {full && <Field label={x("Taluka / locality")}>{[g.taluka, g.locality].filter(Boolean).join(" / ") || "—"}</Field>}
                {full && <Field label={x("Language / channel")}>{g.language} / {g.channel}</Field>}
                {full && <Field label={x("Submitted")}>{formatDate(g.created_at)}</Field>}
                <Field label={x("Version")}>{g.version}</Field>
              </dl>
              {g.access_rules.length > 0 && <div className="text-sm">{x("Access rules:")} <Rules codes={g.access_rules} /></div>}
            </div>

            {!full && (
              <div className="card text-muted">
                <p>{x("Complaint details are hidden for your role")}. {x("You can see the number, status, type and deadline.")}</p>
                {g.access_rules.length > 0 && <div className="mt-2 text-sm"><Rules codes={g.access_rules} /></div>}
              </div>
            )}

            {full && (
              <section className="card space-y-3" aria-labelledby="text-h">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 id="text-h" className="text-lg font-bold">{x("Complaint")}</h2>
                  <span className="rounded bg-gray-100 px-2 py-0.5 text-sm">
                    {g.view_level === "FULL" ? x("Full text") : x("Identity masked")}
                  </span>
                </div>
                <p className="whitespace-pre-wrap rounded-lg bg-gray-50 p-3" lang={g.language}>{g.complaint_text}</p>
                {g.injection_flags && g.injection_flags.length > 0 && (
                  <div role="note" className="rounded-lg border border-saffron-300 bg-saffron-50 p-3 text-sm">
                    <p className="font-semibold text-saffron-800">{x("Instructions inside this complaint were ignored")}</p>
                    <p>{x("The text also tries to tell the system what to do. It was kept as part of the report and not followed. Only staff roles and the active rules can allow an action.")}</p>
                    <ul className="ml-5 mt-1 list-disc">{g.injection_flags.map((f) => <li key={f}>{x(INJECTION_TEXT[f] ?? f)}</li>)}</ul>
                  </div>
                )}
                {g.summary && (
                  <div>
                    <div className="mb-1 flex items-center gap-2"><span className="font-semibold">{x("Summary")}</span><AiLabel text={g.ai_label ?? x("AI-generated, please check")} /></div>
                    <p>{g.summary}</p>
                  </div>
                )}
                {g.complainant && (
                  <p className="text-sm">{x("Complainant:")} <strong>{g.complainant.name ?? "—"}</strong> · {x("Mobile:")} <span className="font-mono">{g.complainant.mobile}</span></p>
                )}
              </section>
            )}

            {full && (
              <section className="card space-y-3" aria-labelledby="ai-h">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 id="ai-h" className="text-lg font-bold">{x("Agent evidence")}</h2>
                  <AiLabel text={x("AI-generated, please check")} />
                </div>
                <p className="text-sm text-muted">{x("The AI only gives evidence. The route was decided by policy (OPA {v}).", { v: g.policy_version ?? "" })}</p>
                <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <Field label={x("Route decision")}>{g.route_decision ?? "—"}</Field>
                  <Field label={x("Gate reasons")}>{g.route_reasons?.length ? <Rules codes={g.route_reasons} /> : x("none")}</Field>
                  <Field label={x("Confidence")}>{pct(g.confidence)}</Field>
                  <Field label={x("LLM confidence")}>{pct(g.llm_confidence)}</Field>
                  <Field label={x("Similar-case agreement")}>{pct(g.rag_agreement)}</Field>
                  <Field label={x("Keyword fit")}>{pct(g.keyword_fit)}</Field>
                  <Field label={x("Sentiment")}>{g.sentiment ?? "—"}</Field>
                  <Field label={x("Priority score")}>{g.priority_score ?? "—"}</Field>
                  <Field label={x("Delay risk")}>{pct(g.delay_risk)}{g.delay_risk_basis ? ` (${g.delay_risk_basis})` : ""}</Field>
                  <Field label={x("Recurring problem")}>{g.recurrence ? x("Yes") : x("No")}</Field>
                  <Field label={x("Danger words")}>{g.danger_words?.length ? g.danger_words.join(", ") : x("none")}</Field>
                  {g.trace_url && (
                    <Field label={x("AI trace")}>
                      <a href={g.trace_url} target="_blank" rel="noopener noreferrer" className="text-brand-700 underline">
                        {x("Open in Langfuse")} {g.trace_public ? x("(public demo trace)") : x("(login needed)")}
                      </a>
                    </Field>
                  )}
                </dl>
                <div>
                  <h3 className="font-semibold">{x("Similar past cases")}</h3>
                  {g.similar_cases?.length ? (
                    <ul className="mt-1 space-y-1">
                      {g.similar_cases.slice(0, 8).map((c, i) => <li key={i} className="rounded bg-gray-50 p-2"><SimpleRecord rec={c} /></li>)}
                    </ul>
                  ) : <p className="text-sm text-muted">{x("None found.")}</p>}
                </div>
              </section>
            )}

            {(g.parent_grievance_id || g.linked_ticket_ids.length > 0) && (
              <section className="card" aria-labelledby="linked-h">
                <h2 id="linked-h" className="text-lg font-bold">{x("Linked tickets (one complaint, several departments)")}</h2>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {g.parent_grievance_id && (
                    <li><Link className="btn-secondary btn-sm font-mono" href={`/complaints/${g.parent_grievance_id}`}>{g.parent_grievance_id} {x("(main)")}</Link></li>
                  )}
                  {g.linked_ticket_ids.filter((x) => x !== g.parent_grievance_id).map((x) => (
                    <li key={x}><Link className="btn-secondary btn-sm font-mono" href={`/complaints/${x}`}>{x}</Link></li>
                  ))}
                </ul>
              </section>
            )}

            <PolicyPanel id={g.grievance_id} version={g.version} />
            <EscalationPanel id={g.grievance_id} version={g.version} />
            {caseworker && <TasksPanel id={g.grievance_id} version={g.version} lead={me?.role === "SUPERVISOR"} />}
            {caseworker && full && <EvidencePanel id={g.grievance_id} version={g.version} />}

            {full && <DuplicatePanel g={g} canDecide={!!caseworker} />}

            {caseworker && me && (
              <section className="card space-y-4" aria-labelledby="act-h">
                <h2 id="act-h" className="text-lg font-bold">{x("Actions")}</h2>
                {flash && <p role="status" className="rounded-lg bg-brand-50 p-2 font-semibold text-brand-800">✓ {flash}</p>}
                <StatusChanger key={`${g.status}-${g.version}`} g={g} onChanged={reloadAll} setOptimistic={setOptimistic} />
                <hr className="border-gray-200" />
                <h3 className="font-semibold">{x("Assignment")}</h3>
                <Assigner key={`a-${g.version}`} g={g} me={me} onChanged={reloadAll} />
              </section>
            )}
            {me?.role === "ADMIN" && (
              <p className="card text-sm text-muted">{x("Administrators do not do casework (policy T-ADMIN-NO-CASEWORK).")}</p>
            )}

            <section className="card" aria-labelledby="tl-h">
              <h2 id="tl-h" className="mb-3 text-lg font-bold">{x("Timeline")}</h2>
              {timeline.length ? <Timeline rows={timeline} /> : <ErrorBox message={x("No timeline available.")} />}
            </section>
          </div>
        );
      }}
    </LoadState>
  );
}
