"use client";
// Extension 07: who holds this case now (duty officer -> supervisor -> senior officer), the current level deadline,
// the human-intervention flag, and every escalation step. The original date and deadline are always shown.
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { api } from "@/services/api";
import { formatDate } from "@/utils/format";

export interface EscalationStep {
  at: string; trigger: string; from_level: number; to_level: number; to_name: string | null; owner: string | null;
  reason: string; previous_due: string | null; new_due: string | null; human_intervention: boolean;
}
interface Timeline {
  level: number; level_name: string; owner: string | null; level_due_at: string | null; needs_human: boolean;
  submitted_at: string; original_due_at: string | null; steps: EscalationStep[];
  reminders: { kind: "CONFIRM" | "DETAILS"; number: number; sent_at: string }[]; citizen_silent: boolean;
}

export default function EscalationPanel({ id, version }: { id: string; version: number }) {
  const { x, lang } = useStaffText();
  const { data } = useLoad(() => api<Timeline>(`/escalations/cases/${encodeURIComponent(id)}`, { auth: "staff" }).catch(() => null),
    `${id}:${version}`);
  if (!data || (data.level === 0 && data.steps.length === 0 && data.reminders.length === 0)) return null;
  const moved = data.level > 0 || data.steps.length > 0;
  return (
    <section className="card space-y-3" aria-labelledby="esc-h">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="esc-h" className="text-lg font-bold">{x(moved ? "Escalation" : "Follow-up")}</h2>
        {moved && <span className="rounded-lg bg-saffron-50 px-2 py-0.5 text-sm font-semibold text-saffron-800">
          {x("Level {n}: {who}", { n: data.level, who: x(data.level_name) })}
        </span>}
      </div>
      {data.needs_human && (
        <p role="alert" className="rounded-lg bg-red-700 p-2 font-semibold text-white">
          {x("Human intervention needed: the senior officer's deadline also passed.")}
        </p>
      )}
      {data.citizen_silent && (
        <p role="alert" className="rounded-lg bg-saffron-100 p-2 font-semibold text-saffron-900">
          {x("Urgent case: the citizen has not replied after the reminders. Please follow up by phone or a visit. The case stays open.")}
        </p>
      )}
      {data.reminders.length > 0 && (
        <div>
          <p className="font-semibold">{x("Reminders to the citizen")}</p>
          <ul className="ml-5 list-disc text-sm">{data.reminders.map((r) => (
            <li key={`${r.kind}${r.number}${r.sent_at}`}>{formatDate(r.sent_at, lang)} · {x(r.kind === "CONFIRM" ? "Reminder {n}: is the problem fixed?" : "Reminder {n}: details needed", { n: r.number })}</li>
          ))}</ul>
          <p className="text-sm text-muted">{x("Silence is never taken as “fixed”: the case is not closed without the citizen's answer.")}</p>
        </div>
      )}
      {moved && <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-2">
        {data.owner && <div className="flex justify-between gap-2 border-b py-1"><dt className="text-muted">{x("Now with")}</dt><dd className="font-semibold">{data.owner}</dd></div>}
        {data.level_due_at && !data.needs_human && <div className="flex justify-between gap-2 border-b py-1"><dt className="text-muted">{x("Level deadline")}</dt><dd className="font-semibold">{formatDate(data.level_due_at, lang)}</dd></div>}
        <div className="flex justify-between gap-2 border-b py-1"><dt className="text-muted">{x("Submitted")}</dt><dd>{formatDate(data.submitted_at, lang)}</dd></div>
        {data.original_due_at && <div className="flex justify-between gap-2 border-b py-1"><dt className="text-muted">{x("Original deadline")}</dt><dd>{formatDate(data.original_due_at, lang)}</dd></div>}
      </dl>}
      <ol className="space-y-2 text-sm">
        {data.steps.map((s, i) => (
          <li key={i} className={`rounded-lg border p-2 ${s.human_intervention ? "border-red-300 bg-red-50" : ""}`}>
            <p className="font-semibold">
              {formatDate(s.at, lang)} · {x(s.trigger === "DISPUTE" ? "Citizen dispute" : "Deadline missed")} ·{" "}
              {s.human_intervention ? x("human intervention flagged") : x("level {a} → {b} ({who})", { a: s.from_level, b: s.to_level, who: x(s.to_name ?? "") })}
            </p>
            <p className="text-muted">
              {s.previous_due && x("Earlier deadline {d}", { d: formatDate(s.previous_due, lang) })}
              {s.new_due && <> · {x("new deadline {d}", { d: formatDate(s.new_due, lang) })}</>}
            </p>
          </li>
        ))}
      </ol>
    </section>
  );
}
