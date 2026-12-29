"use client";
// Extension 03: linked tasks under one complaint. Who has each task, its deadline, whether it can start now or must
// wait, transfers (with history) and hand-off loops stopped and given to the senior officer.
import Link from "next/link";
import { useState } from "react";
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { api, errorDetail } from "@/services/api";
import { getDepartments } from "@/services/complaint.service";
import type { Department } from "@/types/api";
import { formatDate } from "@/utils/format";

export interface Task {
  id: number; grievance_id: string; task_no: number; title: string; department_id: string; department: string | null;
  owner: string | null; due_at: string; status: string; state: "READY" | "WAITING" | "IN_PROGRESS" | "DONE" | "STOPPED";
  waiting_for: number[]; depends_on: number[]; required: boolean; notes: { at: string; text: string }[];
  stopped_reason: string | null; version: number;
  transfers: { kind: string; from: string | null; to: string | null; reason: string; at: string }[];
}
interface CaseTasks { grievance_id: string; status: string; tasks: Task[]; open_required: number[]; can_add: boolean }

const STATE_STYLE: Record<Task["state"], string> = {
  READY: "bg-green-100 text-green-900", WAITING: "bg-gray-200 text-gray-800", IN_PROGRESS: "bg-brand-50 text-brand-800",
  DONE: "bg-green-700 text-white", STOPPED: "bg-red-700 text-white",
};
const STATE_TEXT: Record<Task["state"], string> = {
  READY: "Can start now", WAITING: "Must wait", IN_PROGRESS: "In progress", DONE: "Done", STOPPED: "Stopped: hand-off loop",
};

/** One task with its actions. Used on the case page and on the "Linked tasks" page. */
export function TaskCard({ task, departments, lead, onChanged, showCase = false }: {
  task: Task; departments: Department[]; lead: boolean; onChanged(t: Task): void; showCase?: boolean;
}) {
  const { x, lang } = useStaffText();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [to, setTo] = useState("");
  const [reason, setReason] = useState("");
  const name = (id: string | null) => departments.find((d) => d.department_id === id)?.department_name ?? id ?? "—";

  async function act(path: string, body: Record<string, unknown>) {
    setBusy(true); setMsg(null);
    try {
      const out = await api<Task | { loop_stopped: boolean; task: Task }>(`/tasks/${task.id}/${path}`, { method: "POST", auth: "staff", body });
      const t = "task" in out ? out.task : out;
      if ("loop_stopped" in out && out.loop_stopped) setMsg(x("Loop stopped: the task came back without progress. The senior officer now takes responsibility."));
      setTo(""); setReason("");
      onChanged(t);
    } catch (err) {
      setMsg(errorDetail(err));
    } finally {
      setBusy(false);
    }
  }

  const open = task.state !== "DONE";
  return (
    <li className={`rounded-xl border p-3 ${task.state === "STOPPED" ? "border-red-300 bg-red-50" : "bg-white"}`}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold">
          {showCase && <Link href={`/complaints/${task.grievance_id}`} className="mr-2 font-mono text-brand-700 underline">{task.grievance_id}</Link>}
          {x("Task {n}", { n: task.task_no })}: {task.title}
        </p>
        <span className={`rounded px-2 py-0.5 text-xs font-bold ${STATE_STYLE[task.state]}`}>{x(STATE_TEXT[task.state])}</span>
      </div>
      <p className="text-sm">{name(task.department_id)}{task.owner ? ` · ${task.owner}` : ""} · {x("due {d}", { d: formatDate(task.due_at, lang) })}{task.required ? "" : ` · ${x("optional")}`}</p>
      {task.state === "WAITING" && <p className="text-sm font-semibold text-saffron-800">{x("Waiting for task(s) {n} to be finished first", { n: task.waiting_for.join(", ") })}</p>}
      {task.stopped_reason && <p className="text-sm font-semibold text-red-800">{task.stopped_reason}</p>}
      {task.transfers.length > 0 && (
        <details className="mt-1 text-sm"><summary className="cursor-pointer">{x("Transfer history ({n})", { n: task.transfers.length })}</summary>
          <ol className="ml-5 list-decimal">{task.transfers.map((t, i) => (
            <li key={i}>{formatDate(t.at, lang)} · {t.kind === "LOOP_STOPPED" ? x("refused (loop)") : t.kind === "ASSIGNED" ? x("assigned by senior officer") : x("transferred")}: {name(t.from)} → {name(t.to)} — {t.reason}</li>
          ))}</ol>
        </details>
      )}
      {task.notes.length > 0 && <ul className="ml-5 mt-1 list-disc text-sm text-muted">{task.notes.map((n, i) => <li key={i}>{formatDate(n.at, lang)}: {n.text}</li>)}</ul>}
      {open && (
        <div className="mt-2 flex flex-wrap items-end gap-2">
          {task.state === "READY" && <button type="button" className="btn-primary btn-sm" disabled={busy} onClick={() => void act("start", {})}>{x("Start")}</button>}
          {(task.state === "READY" || task.state === "IN_PROGRESS") && <button type="button" className="btn-secondary btn-sm" disabled={busy} onClick={() => void act("done", {})}>{x("Mark done")}</button>}
          {task.state !== "STOPPED" && (
            <>
              <select className="field w-auto" aria-label={x("Transfer to")} value={to} onChange={(e) => setTo(e.target.value)}>
                <option value="">{x("Transfer to…")}</option>
                {departments.filter((d) => d.department_id !== task.department_id).map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
              </select>
              <input className="field w-48" aria-label={x("Reason")} placeholder={x("Reason")} value={reason} onChange={(e) => setReason(e.target.value)} />
              <button type="button" className="btn-secondary btn-sm" disabled={busy || !to || reason.trim().length < 3} onClick={() => void act("transfer", { to_department_id: to, reason })}>{x("Transfer")}</button>
            </>
          )}
          {task.state === "STOPPED" && lead && (
            <>
              <select className="field w-auto" aria-label={x("Assign to")} value={to} onChange={(e) => setTo(e.target.value)}>
                <option value="">{x("Assign to…")}</option>
                {departments.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
              </select>
              <input className="field w-48" aria-label={x("Reason")} placeholder={x("Reason")} value={reason} onChange={(e) => setReason(e.target.value)} />
              <button type="button" className="btn-primary btn-sm" disabled={busy || !to || reason.trim().length < 3} onClick={() => void act("assign", { department_id: to, reason })}>{x("Assign")}</button>
            </>
          )}
        </div>
      )}
      <p aria-live="polite" className="text-sm font-semibold">{msg}</p>
    </li>
  );
}

export default function TasksPanel({ id, version, lead }: { id: string; version: number; lead: boolean }) {
  const { x } = useStaffText();
  const [tick, setTick] = useState(0);
  const { data, setData } = useLoad(() => api<CaseTasks>(`/tasks/cases/${encodeURIComponent(id)}`, { auth: "staff" }).catch(() => null), `${id}:${version}:${tick}`);
  const deps = useLoad(() => getDepartments(), "departments");
  const [adding, setAdding] = useState(false);
  const [rows, setRows] = useState([{ title: "", department_id: "", due_hours: 48, depends_on: [] as number[] }]);
  const [err, setErr] = useState<string | null>(null);
  if (!data || (!data.tasks.length && !data.can_add)) return null;
  const departments = deps.data ?? [];
  const base = data.tasks.length;

  async function save() {
    setErr(null);
    try {
      await api(`/tasks/cases/${encodeURIComponent(id)}`, { method: "POST", auth: "staff", body: { tasks: rows } });
      setAdding(false);
      setRows([{ title: "", department_id: "", due_hours: 48, depends_on: [] }]);
      setTick((n) => n + 1);
    } catch (e) {
      setErr(errorDetail(e));
    }
  }
  const setRow = (i: number, patch: Partial<(typeof rows)[number]>) => setRows((r) => r.map((row, j) => (j === i ? { ...row, ...patch } : row)));

  return (
    <section className="card space-y-3" aria-labelledby="tasks-h">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="tasks-h" className="text-lg font-bold">{x("Linked tasks")}</h2>
        {data.can_add && !adding && <button type="button" className="btn-secondary btn-sm" onClick={() => setAdding(true)}>{x("Add tasks")}</button>}
      </div>
      {data.open_required.length > 0 && (
        <p className="rounded-lg bg-saffron-50 p-2 text-sm font-semibold text-saffron-800">
          {x("The complaint stays open until all required tasks are done (open: {n}).", { n: data.open_required.join(", ") })}
        </p>
      )}
      <ul className="space-y-2">
        {data.tasks.map((t) => (
          <TaskCard key={t.id} task={t} departments={departments} lead={lead}
                    onChanged={(nt) => { setData((d) => d && { ...d, tasks: d.tasks.map((o) => (o.id === nt.id ? nt : o)) }); setTick((n) => n + 1); }} />
        ))}
      </ul>
      {adding && (
        <div className="space-y-2 rounded-xl border p-3">
          {rows.map((r, i) => (
            <div key={i} className="grid gap-2 sm:grid-cols-[2fr_1.5fr_6rem]">
              <input className="field" aria-label={x("What must be done")} placeholder={x("Task {n}: what must be done", { n: base + i + 1 })} value={r.title} onChange={(e) => setRow(i, { title: e.target.value })} />
              <select className="field" aria-label={x("Department")} value={r.department_id} onChange={(e) => setRow(i, { department_id: e.target.value })}>
                <option value="">{x("Department")}</option>
                {departments.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
              </select>
              <input className="field" type="number" min={1} max={1440} aria-label={x("Hours")} value={r.due_hours} onChange={(e) => setRow(i, { due_hours: Number(e.target.value) || 1 })} />
              {base + i > 0 && (
                <fieldset className="flex flex-wrap items-center gap-3 text-sm sm:col-span-3">
                  <legend className="sr-only">{x("Waits for")}</legend>
                  <span>{x("Waits for")}:</span>
                  {Array.from({ length: base + i }, (_, k) => k + 1).map((n) => (
                    <label key={n} className="flex items-center gap-1">
                      <input type="checkbox" className="h-4 w-4 accent-brand-600" checked={r.depends_on.includes(n)}
                             onChange={(e) => setRow(i, { depends_on: e.target.checked ? [...r.depends_on, n] : r.depends_on.filter((v) => v !== n) })} />
                      {x("Task {n}", { n })}
                    </label>
                  ))}
                </fieldset>
              )}
            </div>
          ))}
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn-secondary btn-sm" onClick={() => setRows((r) => [...r, { title: "", department_id: "", due_hours: 48, depends_on: [] }])}>{x("One more task")}</button>
            <button type="button" className="btn-primary btn-sm" disabled={rows.some((r) => r.title.trim().length < 3 || !r.department_id)} onClick={() => void save()}>{x("Save tasks")}</button>
            <button type="button" className="btn-secondary btn-sm" onClick={() => setAdding(false)}>{x("Cancel")}</button>
          </div>
          {err && <p role="alert" className="text-sm font-semibold text-red-700">{err}</p>}
        </div>
      )}
    </section>
  );
}
