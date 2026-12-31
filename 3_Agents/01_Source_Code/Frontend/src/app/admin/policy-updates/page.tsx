"use client";
// Extension 01: apply a new set of local rules while the system runs. The four files are checked together;
// any problem rejects the whole update (row + cause shown) and the previous rules stay active.
import { useRef, useState } from "react";
import LoadState from "@/components/shared/LoadState";
import { useLoad } from "@/hooks/useLoad";
import { useMe } from "@/hooks/useMe";
import { useStaffText } from "@/lib/staff-text";
import { api, errorDetail } from "@/services/api";
import { formatDate } from "@/utils/format";

const FILES = ["department_directory.csv", "grievance_category_master.csv", "local_rules.csv", "fields.csv"];

interface Problem { file: string; row: number | null; column: string | null; cause: string }
interface Change {
  grievance_id: string; status: string;
  before: { department_id: string; sla_due_at: string; missing_fields: string[]; review_required: boolean };
  after: { department_id: string; sla_due_at: string; missing_fields: string[]; review_required: boolean };
}
interface Result {
  outcome: "ACTIVATED" | "REJECTED" | "ALREADY_ACTIVE" | "CHECKED"; version: string; active_version: string;
  problems: Problem[]; summary: Record<string, unknown>; changes: Change[];
}
interface CaseTest {
  rules: string | null; rejected: boolean; problems: { file?: string; row: number | null; column?: string | null; cause: string }[];
  total?: number; department_changed?: number; review_needed?: number; details_needed?: number; skipped?: number;
}
interface Overview {
  active: string;
  versions: { version: string; status: string; activated_at: string; activated_by: string | null; summary: Record<string, unknown> }[];
  log: { version: string; outcome: string; problems: Problem[]; summary: Record<string, unknown>; actor: string | null; at: string }[];
}

function toBase64(buf: ArrayBuffer): string {
  let s = "";
  const bytes = new Uint8Array(buf);
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

const TONE: Record<string, string> = {
  ACTIVATED: "bg-green-50 text-green-900 border-green-700", CHECKED: "bg-blue-50 text-blue-900 border-blue-700",
  ALREADY_ACTIVE: "bg-gray-50 text-gray-900 border-gray-500", ALREADY_APPLIED: "bg-gray-50 text-gray-900 border-gray-500",
  REJECTED: "bg-red-50 text-red-900 border-red-700",
};

export default function PolicyUpdatesPage() {
  const me = useMe();
  const { x, lang } = useStaffText();
  const canApply = me?.role === "ADMIN";
  const load = useLoad(() => api<Overview>("/policy", { auth: "staff" }));
  const picker = useRef<HTMLInputElement>(null);
  const [version, setVersion] = useState("");
  const [picked, setPicked] = useState<File[]>([]);
  const [casesSkipped, setCasesSkipped] = useState(false); // policy_cases.csv picked with the rules: test data only
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);

  function onPick(list: FileList | null) {
    const files = [...(list ?? [])].filter((f) => FILES.includes(f.name));
    setPicked(files);
    setCasesSkipped([...(list ?? [])].some((f) => f.name === "policy_cases.csv"));
    setResult(null);
    // a folder picked as a whole is named like the version (V2, V3, V4)
    const folder = (list?.[0] as (File & { webkitRelativePath?: string }) | undefined)?.webkitRelativePath?.split("/")[0];
    if (folder && /^V\d{1,3}$/.test(folder)) setVersion(folder);
  }

  async function send(dryRun: boolean) {
    setError(null);
    setResult(null);
    if (!/^V\d{1,3}$/.test(version)) { setError(x("Enter the version name, like V2.")); return; }
    const missing = FILES.filter((n) => !picked.some((f) => f.name === n));
    if (missing.length) { setError(x("All four files are needed. Missing: {files}", { files: missing.join(", ") })); return; }
    setBusy(true);
    try {
      const files: Record<string, string> = {};
      for (const f of picked) files[f.name] = toBase64(await f.arrayBuffer());
      setResult(await api<Result>("/policy/activate", { method: "POST", auth: "staff", body: { version, files, dry_run: dryRun } }));
      load.reload();
    } catch (err) {
      setError(errorDetail(err));
    } finally {
      setBusy(false);
    }
  }

  // "Test the rules": policy_cases.csv is TEST data. The server only counts; nothing is saved or activated.
  const casePicker = useRef<HTMLInputElement>(null);
  const [testing, setTesting] = useState(false);
  const [caseResult, setCaseResult] = useState<CaseTest | null>(null);
  const [caseError, setCaseError] = useState<string | null>(null);

  async function testCases() {
    setCaseError(null);
    setCaseResult(null);
    const f = casePicker.current?.files?.[0];
    if (!f) { setCaseError(x("Choose the policy_cases.csv file.")); return; }
    const useFiles = FILES.every((n) => picked.some((p) => p.name === n));
    setTesting(true);
    try {
      const body: Record<string, unknown> = { cases: toBase64(await f.arrayBuffer()) };
      if (useFiles) {
        const files: Record<string, string> = {};
        for (const p of picked) files[p.name] = toBase64(await p.arrayBuffer());
        body.files = files;
        if (/^V\d{1,3}$/.test(version)) body.version = version;
      }
      setCaseResult(await api<CaseTest>("/policy/test-cases", { method: "POST", auth: "staff", body, timeoutMs: 60000 }));
    } catch (err) {
      setCaseError(errorDetail(err));
    } finally {
      setTesting(false);
    }
  }

  const s = result?.summary ?? {};
  const list = (v: unknown) => (Array.isArray(v) && v.length ? v.join(", ") : "—");
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-semibold text-brand-800">{x("Policy updates")}</h1>
        <p className="max-w-3xl">{x("Apply new local rules while the system runs: department, deadline, review and intake questions. The four files are checked together. If anything is wrong, nothing changes and the current rules stay active.")}</p>
      </div>

      <LoadState {...load}>
        {(o) => (
          <>
            <p className="text-lg">{x("Active rules:")} <b className="rounded-lg bg-brand-50 px-3 py-1 text-brand-800">{o.active}</b></p>

            {canApply && (
              <section className="card space-y-4" aria-labelledby="up-h">
                <h2 id="up-h" className="text-xl font-bold">{x("Apply an update")}</h2>
                <div className="grid gap-4 md:grid-cols-[12rem_minmax(0,1fr)]">
                  <label className="grid min-w-0 gap-1 font-semibold">{x("Version")}
                    <input value={version} onChange={(e) => setVersion(e.target.value.trim().toUpperCase())} placeholder="V2" maxLength={4}
                           className="w-full min-w-0 rounded-lg border border-gray-400 px-3 py-2 font-mono" />
                  </label>
                  <div className="grid min-w-0 gap-1">
                    <span className="font-semibold">{x("The four files")}</span>
                    <input ref={picker} type="file" accept=".csv,text/csv" multiple onChange={(e) => onPick(e.target.files)}
                           className="w-full min-w-0 rounded-lg border border-dashed border-gray-400 p-3" />
                    <p className="text-sm text-muted">{FILES.map((n) => (
                      <span key={n} className={`mr-3 inline-block ${picked.some((f) => f.name === n) ? "font-semibold text-green-800" : ""}`}>
                        {picked.some((f) => f.name === n) ? "✓ " : "○ "}{n}</span>))}</p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-3">
                  <button type="button" className="btn-secondary" disabled={busy} onClick={() => void send(true)}>{x("Check first (nothing changes)")}</button>
                  <button type="button" className="btn-primary" disabled={busy} onClick={() => void send(false)}>{busy ? x("Please wait…") : x("Activate")}</button>
                </div>
                {casesSkipped && (
                  <p role="status" className="rounded-lg bg-blue-50 p-3 text-sm text-blue-900">
                    {x("policy_cases.csv is test data. It was not imported.")} {x("Use “Test the rules” below to check it.")}
                  </p>
                )}
                {error && <p role="alert" className="font-semibold text-red-800">{error}</p>}
              </section>
            )}

            {result && (
              <section className={`rounded-2xl border-l-8 p-5 ${TONE[result.outcome]}`} aria-live="polite">
                <h2 className="text-xl font-bold">
                  {result.outcome === "ACTIVATED" ? x("{v} is now active", { v: result.version })
                    : result.outcome === "CHECKED" ? x("{v} checked: no problems found (not active yet)", { v: result.version })
                      : result.outcome === "ALREADY_ACTIVE" ? x("{v} was already applied. Nothing changed again.", { v: result.version })
                        : x("{v} rejected. {a} stays active.", { v: result.version, a: result.active_version })}
                </h2>
                {result.problems.length > 0 && (
                  <div className="table-wrap mt-3"><table className="w-full text-left text-sm">
                    <thead><tr><th className="py-1">{x("File")}</th><th>{x("Row")}</th><th>{x("Column")}</th><th>{x("What is wrong")}</th></tr></thead>
                    <tbody>{result.problems.map((p, i) => (
                      <tr key={i} className="border-t border-red-200"><td className="py-1 font-mono">{p.file}</td><td>{p.row ?? "—"}</td>
                        <td className="font-mono">{p.column ?? "—"}</td><td>{p.cause}</td></tr>))}</tbody>
                  </table></div>
                )}
                {(result.outcome === "ACTIVATED" || result.outcome === "CHECKED") && (
                  <>
                    <dl className="mt-3 grid gap-2 sm:grid-cols-3">
                      <div><dt className="text-sm">{x("Open cases changed")}</dt><dd className="text-2xl font-bold">{String(s.cases_changed ?? 0)}</dd></div>
                      <div><dt className="text-sm">{x("Moved to another department")}</dt><dd className="text-2xl font-bold">{String(s.cases_moved ?? 0)}</dd></div>
                      <div><dt className="text-sm">{x("Need more details from the citizen")}</dt><dd className="text-2xl font-bold">{String(s.cases_need_info ?? 0)}</dd></div>
                    </dl>
                    <p className="mt-2 text-sm">{x("New departments")}: {list(s.new_departments)} · {x("New questions")}: {list(s.new_fields)}</p>
                    {result.changes.length > 0 && (
                      <div className="table-wrap mt-3 bg-white">
                        <table className="w-full text-left text-sm">
                          <thead><tr><th className="p-2">{x("Complaint")}</th><th>{x("Department")}</th><th>{x("Deadline")}</th><th>{x("Questions to ask")}</th></tr></thead>
                          <tbody>{result.changes.map((c) => (
                            <tr key={c.grievance_id} className="border-t">
                              <td className="p-2 font-mono">{c.grievance_id}</td>
                              <td>{c.before.department_id === c.after.department_id ? c.after.department_id : <><s>{c.before.department_id}</s> → <b>{c.after.department_id}</b></>}</td>
                              <td>{formatDate(c.before.sla_due_at, lang)} → <b>{formatDate(c.after.sla_due_at, lang)}</b></td>
                              <td>{list(c.after.missing_fields)}</td>
                            </tr>))}</tbody>
                        </table>
                      </div>
                    )}
                  </>
                )}
              </section>
            )}

            {canApply && (
              <section className="card space-y-4" aria-labelledby="test-h">
                <h2 id="test-h" className="text-xl font-bold">{x("Test the rules")}</h2>
                <p className="max-w-3xl text-sm">{x("Choose policy_cases.csv to see what the rules would do to each test case. It is test data only: nothing is saved, and the active rules do not change. If the four files are chosen above, they are tested instead of the active rules.")}</p>
                <div className="flex flex-wrap items-end gap-3">
                  <label className="grid w-full min-w-0 gap-1 font-semibold sm:w-auto sm:min-w-72 sm:flex-1">{x("Test cases file")}
                    <input ref={casePicker} type="file" accept=".csv,text/csv" onChange={() => { setCaseResult(null); setCaseError(null); }}
                           className="w-full min-w-0 rounded-lg border border-dashed border-gray-400 p-3 font-normal" />
                  </label>
                  <button type="button" className="btn-secondary" disabled={testing} onClick={() => void testCases()}>
                    {testing ? x("Please wait…") : x("Test (nothing is saved)")}
                  </button>
                </div>
                {caseError && <p role="alert" className="font-semibold text-red-800">{caseError}</p>}
                {caseResult && (
                  <div aria-live="polite" className="space-y-2">
                    <p className="text-sm">{x("Rules tested:")} <b>{caseResult.rules ?? "—"}</b></p>
                    {caseResult.rejected ? (
                      <p className="font-semibold text-red-800">{x("The four files have problems, so they cannot be tested. Use “Check first” above to see them.")}</p>
                    ) : (
                      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                        {([["Total cases", caseResult.total], ["Department changes", caseResult.department_changed],
                           ["Cases needing review", caseResult.review_needed], ["Cases needing details", caseResult.details_needed]] as const).map(([k, v]) => (
                          <div key={k} className="rounded-xl bg-brand-50 p-4"><dt className="text-sm">{x(k)}</dt><dd className="text-2xl font-bold">{String(v ?? 0)}</dd></div>
                        ))}
                      </dl>
                    )}
                    {!caseResult.rejected && (caseResult.skipped ?? 0) > 0 && (
                      <p className="text-sm text-muted">{x("{n} row(s) skipped:", { n: String(caseResult.skipped) })}{" "}
                        {caseResult.problems.map((p) => `${x("row")} ${p.row}: ${p.cause}`).join("; ")}</p>
                    )}
                    {!caseResult.rejected && <p className="text-xs text-muted">{x("Department changes are counted against the original rules (V1).")}</p>}
                  </div>
                )}
              </section>
            )}

            <section className="card" aria-labelledby="log-h">
              <h2 id="log-h" className="text-xl font-bold">{x("Version log")}</h2>
              <div className="table-wrap mt-3"><table className="w-full text-left text-sm">
                <thead className="text-muted [&_th]:px-2"><tr><th className="py-2">{x("When")}</th><th>{x("Version")}</th><th>{x("Result")}</th><th>{x("By")}</th><th>{x("Details")}</th></tr></thead>
                <tbody>{o.log.map((e, i) => (
                  <tr key={i} className="border-t border-gray-200 align-top [&_td]:px-2 [&_td]:py-2">
                    <td className="whitespace-nowrap">{formatDate(e.at, lang)}</td><td className="font-mono">{e.version}</td>
                    <td><span className={`rounded border px-2 py-0.5 text-xs font-bold ${TONE[e.outcome] ?? ""}`}>{e.outcome}</span></td>
                    <td>{e.actor ?? "—"}</td>
                    <td>{e.problems.length ? e.problems.map((p) => `${p.file}${p.row ? ` row ${p.row}` : ""}: ${p.cause}`).join("; ")
                      : e.summary && "cases_changed" in e.summary ? x("{n} open case(s) re-checked", { n: String(e.summary.cases_changed) }) : ""}</td>
                  </tr>))}
                  {o.versions.filter((v) => v.version === "V1").map((v) => (
                    <tr key="v1" className="border-t border-gray-200 [&_td]:px-2"><td className="py-2">{formatDate(v.activated_at, lang)}</td><td className="font-mono">V1</td>
                      <td><span className="rounded border px-2 py-0.5 text-xs font-bold">{x("ORIGINAL")}</span></td><td>dataset</td><td>{x("The original dataset")}</td></tr>))}
                </tbody>
              </table></div>
            </section>
          </>
        )}
      </LoadState>
    </div>
  );
}
