"use client";
// Extension 01: the local rules in force on this case, what is still missing, and what each update changed.
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { api } from "@/services/api";
import { formatDate } from "@/utils/format";

interface CaseRules {
  policy_version: string | null; review_required: boolean; review_reasons: string[];
  missing_fields: string[]; invalid_fields: string[]; questions: Record<string, string>;
  answers: Record<string, string | number | boolean> | null; evidence_mode: string | null;
  escalation_hours: [number, number] | null;
  changes: { version: string; at: string; before: Record<string, unknown>; after: Record<string, unknown> }[];
}

export default function PolicyPanel({ id, version }: { id: string; version: number }) {
  const { x, lang } = useStaffText();
  const { data } = useLoad(() => api<CaseRules>(`/policy/cases/${encodeURIComponent(id)}`, { auth: "staff" }).catch(() => null),
    `${id}:${version}`);
  if (!data) return null;
  const need = [...data.missing_fields, ...data.invalid_fields];
  const answered = Object.entries(data.answers ?? {});
  return (
    <section className="card space-y-3" aria-labelledby="rules-h">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="rules-h" className="text-lg font-bold">{x("Local rules")}</h2>
        <span className="rounded-lg bg-brand-50 px-2 py-0.5 text-sm font-semibold text-brand-800">{x("Rules in force: {v}", { v: data.policy_version ?? "V1" })}</span>
      </div>
      {data.review_required && data.review_reasons.includes("R-LOCAL-REVIEW") && (
        <p className="rounded-lg bg-saffron-50 p-2 font-semibold text-saffron-800">{x("An officer must review this case (local rule).")}</p>
      )}
      {need.length > 0 && (
        <div className="rounded-lg bg-red-50 p-3">
          <p className="font-semibold text-red-900">{x("Details still needed from the citizen")}</p>
          <ul className="ml-5 list-disc">{need.map((f) => <li key={f}>{data.questions[f] ?? f}</li>)}</ul>
        </div>
      )}
      {answered.length > 0 && (
        <div><p className="font-semibold">{x("Answers given")}</p>
          <dl className="grid gap-x-4 sm:grid-cols-2">{answered.map(([k, v]) => (
            <div key={k} className="flex justify-between gap-2 border-b py-1"><dt className="text-muted">{k}</dt><dd>{String(v)}</dd></div>))}</dl></div>
      )}
      {data.evidence_mode && (
        <p><span className="text-muted">{x("Proof needed to close")}:</span> <b>{x(data.evidence_mode === "before_after" ? "Before and after photos" : "Officer work note")}</b></p>
      )}
      {data.escalation_hours && (
        <p className="text-sm">{x("Escalation time: supervisor {a} h, senior officer {b} h", { a: data.escalation_hours[0], b: data.escalation_hours[1] })}</p>
      )}
      {data.changes.length > 0 && (
        <div>
          <p className="font-semibold">{x("What each update changed")}</p>
          <ol className="mt-1 space-y-1 text-sm">{data.changes.map((c) => {
            const parts: string[] = [];
            if (c.before.department_id !== c.after.department_id) parts.push(x("department {a} → {b}", { a: String(c.before.department_id), b: String(c.after.department_id) }));
            if (c.before.sla_due_at !== c.after.sla_due_at) parts.push(x("deadline {a} → {b}", { a: formatDate(String(c.before.sla_due_at), lang), b: formatDate(String(c.after.sla_due_at), lang) }));
            const asks = (c.after.missing_fields as string[]) ?? [];
            if (asks.length) parts.push(x("asks for: {f}", { f: asks.join(", ") }));
            return <li key={c.version}><b className="font-mono">{c.version}</b> · {formatDate(c.at, lang)} — {parts.join("; ")}</li>;
          })}</ol>
        </div>
      )}
    </section>
  );
}
