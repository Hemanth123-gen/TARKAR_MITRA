"use client";
import Link from "next/link";
import { useState, type ReactNode } from "react";
import Spinner from "@/components/shared/Spinner";
import { useLoad } from "@/hooks/useLoad";
import { useMe } from "@/hooks/useMe";
import { useSiteLinks } from "@/hooks/useSiteLinks";
import { api, errorDetail } from "@/services/api";
import type { AiHealth, Me, Role } from "@/types/api";
import { formatDate } from "@/utils/format";

type Json = Record<string, unknown>;
const STAFF: Role[] = ["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR", "ADMIN"];
const LEADS: Role[] = ["SUPERVISOR", "ADMIN"];

function Pass({ ok, children, tone }: { ok: boolean; children: ReactNode; tone?: "warn" | "na" }) {
  const cls = ok ? "bg-brand-600 text-white" : tone === "warn" ? "bg-saffron-100 text-saffron-700 border border-saffron-700"
    : tone === "na" ? "bg-gray-200 text-ink" : "bg-red-700 text-white";
  const icon = ok ? "✓" : tone === "warn" ? "◐" : tone === "na" ? "–" : "✗";
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap rounded-md px-2 py-0.5 text-sm font-bold ${cls}`}>
      {icon} {children}
    </span>
  );
}

function statusTone(s: unknown): "warn" | "na" | undefined {
  const v = String(s).toLowerCase();
  if (v === "partial" || v === "warning" || v === "in progress") return "warn";
  if (v === "n/a" || v === "na" || v === "not applicable" || v === "skipped") return "na";
  return undefined;
}

function statusOk(s: unknown): boolean {
  return typeof s === "string" && ["ok", "done", "pass", "passed"].includes(s.toLowerCase());
}

function TrustButton({ n, title, desc, roles, me, method = "GET", path, render }: {
  n: number; title: string; desc: string; roles: Role[]; me: Me | null; method?: "GET" | "POST"; path: string;
  render(data: Json): ReactNode;
}) {
  const [busy, setBusy] = useState(false);
  const [data, setData] = useState<Json | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ms, setMs] = useState<number | null>(null);
  const allowed = !!me && roles.includes(me.role);

  async function run() {
    setBusy(true);
    setError(null);
    const t0 = performance.now();
    try {
      setData(await api<Json>(path, { method, auth: "staff", timeoutMs: 120000 }));
      setMs(Math.round(performance.now() - t0));
    } catch (err) {
      setError(errorDetail(err));
      setData(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card space-y-3" aria-labelledby={`tb-${n}`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id={`tb-${n}`} className="text-lg font-bold">
            <span className="mr-2 inline-flex h-8 w-8 items-center justify-center rounded-full bg-brand-600 text-white">{n}</span>
            {title}
          </h2>
          <p className="text-sm text-muted">{desc}</p>
        </div>
        <button type="button" className="btn-primary" disabled={!allowed || busy} onClick={() => void run()}>
          {busy ? "Running…" : `Run: ${title}`}
        </button>
      </div>
      {!allowed && (
        <p className="text-sm text-muted">
          {me ? `Needs role: ${roles.join(" / ").replace(/_/g, " ").toLowerCase()}.` : <>Staff sign-in needed. <Link className="text-brand-700 underline" href="/officer?next=/trust-centre">Sign in</Link></>}
        </p>
      )}
      <div aria-live="polite">
        {busy && <Spinner label="Running…" />}
        {error && <p role="alert" className="rounded-lg bg-red-50 p-3 font-semibold text-red-900">{error}</p>}
        {data && (
          <div className="space-y-2">
            {render(data)}
            {ms !== null && <p className="text-xs text-muted">Answered in {ms} ms.</p>}
          </div>
        )}
      </div>
    </section>
  );
}

function Kv({ obj }: { obj: Json }) {
  return (
    <dl className="grid grid-cols-2 gap-2 text-sm">
      {Object.entries(obj).filter(([, v]) => v === null || typeof v !== "object").map(([k, v]) => (
        <div key={k}>
          <dt className="text-xs font-semibold uppercase text-muted">{k.replace(/_/g, " ")}</dt>
          <dd className="break-words">{v === null ? "—" : String(v)}</dd>
        </div>
      ))}
    </dl>
  );
}

function AuditResult({ d }: { d: Json }) {
  return (
    <div className="space-y-2">
      <p className="text-lg"><Pass ok={!!d.ok}>{String(d.message ?? "")}</Pass></p>
      <p className="text-sm">Rows checked: <strong>{String(d.rows_checked)}</strong> · Signed checkpoints checked: <strong>{String(d.checkpoints_checked)}</strong></p>
      {!d.ok && <p className="text-sm font-semibold text-red-800">First bad record: #{String(d.first_bad_record)} — {String(d.problem ?? "")}</p>}
      {typeof d.public_key === "string" && <p className="break-all text-xs text-muted">Ed25519 public key: <span className="font-mono">{d.public_key}</span></p>}
    </div>
  );
}

function AsvsResult({ d }: { d: Json }) {
  const chapters = (Array.isArray(d.chapters) ? d.chapters : []) as Json[];
  const summary = (d.summary ?? {}) as Record<string, number>;
  return (
    <div className="space-y-2">
      <p className="text-sm"><strong>{String(d.standard ?? "OWASP ASVS")}</strong> · Level {String(d.target_level ?? 2)} ·{" "}
        {Object.entries(summary).map(([k, v]) => `${v} ${k}`).join(", ")}</p>
      {typeof d.scope_note === "string" && <p className="text-xs text-muted">{d.scope_note}</p>}
      <div className="table-wrap">
        <table className="data-table">
          <thead><tr><th scope="col">Chapter</th><th scope="col">Status</th><th scope="col">How</th><th scope="col">Proof</th></tr></thead>
          <tbody>
            {chapters.map((c) => (
              <tr key={String(c.id)}>
                <td className="whitespace-nowrap"><span className="font-mono">{String(c.id)}</span> {String(c.name)}</td>
                <td><Pass ok={statusOk(c.status)} tone={statusTone(c.status)}>{String(c.status)}</Pass></td>
                <td className="min-w-64">{String(c.how ?? "")}</td>
                <td className="text-xs">{Array.isArray(c.proof) ? (c.proof as string[]).map((p) => <div key={p} className="font-mono">{p}</div>) : null}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ScansResult({ d }: { d: Json }) {
  if (d.available === false) return <p>{String(d.message ?? "No scan report yet.")}</p>;
  const sections = Object.entries(d).filter(([k, v]) => v && typeof v === "object" && !Array.isArray(v) && !["tools", "images"].includes(k)) as [string, Json][];
  const images = ((d.images as Json | undefined)?.images ?? {}) as Record<string, Json>;
  return (
    <div className="space-y-3">
      <p className="text-sm">Generated {formatDate(String(d.generated_at ?? ""))}.{" "}
        {d.tools && typeof d.tools === "object" ? `Tools: ${Object.entries(d.tools as Json).map(([k, v]) => `${k} ${v}`).join(", ")}` : ""}</p>
      <div className="grid gap-3 md:grid-cols-3">
        {sections.map(([k, v]) => (
          <div key={k} className="rounded-lg border border-gray-200 p-3">
            <p className="mb-1 font-semibold">{k.replace(/_/g, " ")} {"status" in v && <Pass ok={statusOk(v.status)} tone={statusTone(v.status)}>{String(v.status)}</Pass>}</p>
            <Kv obj={Object.fromEntries(Object.entries(v).filter(([kk]) => kk !== "status"))} />
          </div>
        ))}
      </div>
      {Object.keys(images).length > 0 && (
        <div className="table-wrap">
          <table className="data-table">
            <caption className="p-2 text-left text-sm text-muted">{String((d.images as Json).note ?? "Container images")}</caption>
            <thead><tr><th scope="col">Image</th><th scope="col">Status</th><th scope="col">HIGH</th><th scope="col">CRITICAL</th></tr></thead>
            <tbody>
              {Object.entries(images).map(([name, v]) => (
                <tr key={name}><td className="font-mono">{name}</td><td>{String(v.status ?? "")}</td><td>{String(v.HIGH ?? "—")}</td><td>{String(v.CRITICAL ?? "—")}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function LoadResult({ d }: { d: Json }) {
  if (d.available === false) return <p>{String(d.message ?? "No load test stored yet.")}</p>;
  const failures = Number(d.failures ?? 0);
  const endpoints = (Array.isArray(d.endpoints) ? d.endpoints : []) as Json[];
  return (
    <div className="space-y-3">
      <p><Pass ok={failures === 0}>{failures === 0 ? "No failed requests" : `${failures} failed requests`}</Pass></p>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[["Users", d.users], ["Duration", `${d.duration_s} s`], ["Requests", d.requests], ["Requests/s", d.rps],
          ["p50", `${d.p50_ms} ms`], ["p95", `${d.p95_ms} ms`], ["Tool", d.tool], ["Stored", d.stored_at ? formatDate(new Date(Number(d.stored_at) * 1000).toISOString()) : "—"]]
          .map(([k, v]) => (
            <div key={String(k)} className="rounded-lg bg-gray-50 p-2">
              <dt className="text-xs font-semibold uppercase text-muted">{String(k)}</dt>
              <dd className="text-lg font-bold">{String(v ?? "—")}</dd>
            </div>
          ))}
      </dl>
      {typeof d.target === "string" && <p className="text-xs text-muted">Target: {d.target}</p>}
      {endpoints.length > 0 && (
        <div className="table-wrap">
          <table className="data-table">
            <thead><tr>{Object.keys(endpoints[0]).map((k) => <th key={k} scope="col">{k}</th>)}</tr></thead>
            <tbody>
              {endpoints.map((e, i) => <tr key={i}>{Object.keys(endpoints[0]).map((k) => <td key={k}>{String(e[k] ?? "")}</td>)}</tr>)}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-xs text-muted">A new run is started from the server with scripts/load_test/run.sh; it stores its result here (supervisor). The browser does not start load tests.</p>
    </div>
  );
}

function FailureResult({ d }: { d: Json }) {
  const scenarios = (Array.isArray(d.scenarios) ? d.scenarios : []) as Json[];
  const live = (d.live_now ?? {}) as Json;
  return (
    <div className="space-y-3">
      <p className="text-lg"><Pass ok={!!d.passed}>{d.passed ? "Still safe in every scenario" : "A scenario failed"}</Pass></p>
      <div className="table-wrap">
        <table className="data-table">
          <thead><tr><th scope="col">Scenario</th><th scope="col">Expected</th><th scope="col">Observed</th><th scope="col">Result</th></tr></thead>
          <tbody>
            {scenarios.map((s) => (
              <tr key={String(s.scenario)}>
                <td className="font-semibold">{String(s.scenario)}</td>
                <td>{String(s.expected)}</td>
                <td className="font-mono text-xs">{Object.entries((s.observed ?? {}) as Json).map(([k, v]) => <div key={k}>{k}: {Array.isArray(v) ? v.join(", ") : String(v)}</div>)}</td>
                <td><Pass ok={!!s.passed}>{s.passed ? "safe" : "unsafe"}</Pass></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-sm">Live now: GPU worker {live.gpu_worker_online ? "online" : "offline"}, CPU backup {live.cpu_backup ? "ready" : "offline"}.</p>
      {typeof d.note === "string" && <p className="text-xs text-muted">{d.note}</p>}
    </div>
  );
}

function AiHealthCard({ me }: { me: Me | null }) {
  const links = useSiteLinks();
  const health = useLoad(() => api<AiHealth>("/health/ai"));
  const canWorker = !!me && LEADS.includes(me.role);
  const worker = useLoad(() => (canWorker ? api<Json>("/worker/status", { auth: "staff" }) : Promise.resolve(null)), String(canWorker));
  const h = health.data;
  return (
    <section className="card space-y-3" aria-labelledby="ai-health">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="ai-health" className="text-lg font-bold">AI health (live)</h2>
        <button type="button" className="btn-secondary btn-sm" onClick={() => { health.reload(); worker.reload(); }}>Refresh</button>
      </div>
      {!h && health.loading && <Spinner label="Checking…" />}
      {!h && health.error ? <p role="alert" className="font-semibold text-red-800">{errorDetail(health.error)}</p> : null}
      {h && (
        <div className="flex flex-wrap gap-3" aria-live="polite">
          <span className={`rounded-lg px-3 py-2 font-semibold ${h.gpu_worker === "online" ? "bg-brand-600 text-white" : "bg-gray-200 text-ink"}`}>GPU worker: {h.gpu_worker}</span>
          <span className={`rounded-lg px-3 py-2 font-semibold ${h.cpu_backup === "ready" ? "bg-brand-600 text-white" : "bg-red-700 text-white"}`}>CPU backup: {h.cpu_backup}</span>
          <span className="rounded-lg bg-saffron-50 px-3 py-2 font-semibold text-saffron-700">Mode: {h.mode}</span>
        </div>
      )}
      {worker.data && Array.isArray(worker.data.workers) && (
        <p className="text-sm">Connected workers: {(worker.data.workers as Json[]).length === 0 ? "none" : (worker.data.workers as Json[]).map((w) => `${w.worker_id} (${w.online ? "online" : "offline"})`).join(", ")}</p>
      )}
      <p className="text-sm text-muted">If every AI model is offline, complaints still register and go to officer review. Nothing is rejected.</p>
      <div className="flex flex-wrap gap-3 text-sm">
        {links.status && <a className="btn-secondary btn-sm" href={links.status} target="_blank" rel="noopener noreferrer">Public status page ↗</a>}
        {links.langfuse && <a className="btn-secondary btn-sm" href={links.langfuse} target="_blank" rel="noopener noreferrer">AI traces (Langfuse) ↗</a>}
      </div>
    </section>
  );
}

export default function TrustCentrePage() {
  const me = useMe();
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Trust & Scale Centre · विश्वास व क्षमता केंद्र</h1>
        <p className="text-muted">Five checks anyone on the panel can press. None of them needs the laptop GPU.</p>
      </div>
      <AiHealthCard me={me} />
      <TrustButton n={1} me={me} roles={STAFF} title="Verify audit log" path="/trust/audit/verify"
        desc="Recomputes the whole hash chain and checks every Ed25519-signed checkpoint. Any edited record is found."
        render={(d) => <AuditResult d={d} />} />
      <TrustButton n={2} me={me} roles={STAFF} title="ASVS 5.0 Level 2 checklist" path="/trust/asvs"
        desc="OWASP Application Security Verification Standard, chapter by chapter, with the files that prove each control."
        render={(d) => <AsvsResult d={d} />} />
      <TrustButton n={3} me={me} roles={STAFF} title="Security scan reports" path="/trust/scans"
        desc="Latest dependency, secret, static-analysis and container-image scans."
        render={(d) => <ScansResult d={d} />} />
      <TrustButton n={4} me={me} roles={STAFF} title="Load test results" path="/trust/load-test"
        desc="Latest Locust run against the live system: users, requests per second, p50 / p95 response times, failures."
        render={(d) => <LoadResult d={d} />} />
      <TrustButton n={5} me={me} roles={LEADS} method="POST" title="Failure test" path="/trust/failure-test"
        desc="Switches off the GPU worker, every AI model, and the policy engine — for this one request only — and shows the system stays safe."
        render={(d) => <FailureResult d={d} />} />
    </div>
  );
}
