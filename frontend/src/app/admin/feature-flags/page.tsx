"use client";
import { useState } from "react";
import LoadState from "@/components/shared/LoadState";
import { useLoad } from "@/hooks/useLoad";
import { useMe } from "@/hooks/useMe";
import { useStaffText } from "@/lib/staff-text";
import { api, ApiError, errorDetail } from "@/services/api";
import type { FeatureFlag } from "@/types/api";
import { formatDate } from "@/utils/format";

function Flags() {
  const me = useMe();
  const { x } = useStaffText();
  const canEdit = me?.role === "ADMIN";
  const load = useLoad(() => api<FeatureFlag[]>("/features", { auth: "staff" }));
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  async function toggle(f: FeatureFlag) {
    setBusy(f.key);
    setMsg(null);
    try {
      const out = await api<{ key: string; enabled: boolean }>(`/features/${encodeURIComponent(f.key)}`, {
        method: "PUT", auth: "staff", body: { enabled: !f.enabled },
      });
      setMsg(x("{key} is now {state} (audited, sent to OPA).", { key: out.key, state: out.enabled ? x("ON") : x("OFF") }));
      load.reload();
    } catch (err) {
      setMsg(errorDetail(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="space-y-3" aria-labelledby="flags-h">
      <h2 id="flags-h" className="text-xl font-bold">{x("Feature flags")}</h2>
      <p className="text-sm text-muted">
        {x("One-click on/off for optional features.")} {canEdit ? x("Every change is audited.") : x("Only an administrator can switch flags.")}{" "}
        {x("Flags can never override a safety rule (they are not read by the route / status / access policies).")}
      </p>
      <p aria-live="polite" className="text-sm font-semibold">{msg}</p>
      <LoadState {...load}>
        {(flags) => (
          <ul className="space-y-3">
            {flags.map((f) => (
              <li key={f.key} className="card flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="font-mono font-semibold">{f.key}</p>
                  <p className="text-sm">{f.description}</p>
                  {f.updated_at && <p className="text-xs text-muted">{x("Last change {date}", { date: formatDate(f.updated_at) })}</p>}
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={f.enabled}
                  aria-label={`${f.key}: ${f.enabled ? x("on") : x("off")}`}
                  disabled={!canEdit || busy === f.key}
                  onClick={() => void toggle(f)}
                  className={`btn min-w-28 ${f.enabled ? "bg-brand-600 text-white hover:bg-brand-700" : "border-2 border-gray-400 bg-white text-ink"}`}
                >
                  {busy === f.key ? "…" : f.enabled ? x("ON") : x("OFF")}
                </button>
              </li>
            ))}
          </ul>
        )}
      </LoadState>
    </section>
  );
}

interface Clock { real_utc: string; business_utc: string; offset_hours: number }

function DemoClock() {
  const { x } = useStaffText();
  const load = useLoad(() => api<Clock>("/demo/clock", { auth: "staff" }));
  const [hours, setHours] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  async function setClock(h: number) {
    setBusy(true);
    setMsg(null);
    try {
      await api("/demo/clock", { method: "PUT", auth: "staff", body: { offset_hours: h } });
      setMsg(x("Business clock set to +{h} h.", { h }));
      load.reload();
    } catch (err) {
      setMsg(errorDetail(err));
    } finally {
      setBusy(false);
    }
  }

  async function slaCheck() {
    setBusy(true);
    setMsg(null);
    try {
      const r = await api<{ scanned: number; warnings: number; escalations: number }>("/demo/sla-check", { method: "POST", auth: "staff" });
      setMsg(x("SLA check: {scanned} scanned, {warnings} warnings, {escalations} escalations.", { scanned: r.scanned, warnings: r.warnings, escalations: r.escalations }));
    } catch (err) {
      setMsg(errorDetail(err));
    } finally {
      setBusy(false);
    }
  }

  if (load.error instanceof ApiError && load.error.status === 404) {
    return <p className="card text-muted">{x("Demo controls are switched off (not in demo mode).")}</p>;
  }
  return (
    <section className="card space-y-3" aria-labelledby="clock-h">
      <h2 id="clock-h" className="text-xl font-bold">{x("Demo clock (demo mode only)")}</h2>
      <p className="text-sm text-muted">{x("Move the business clock forward to show SLA warnings and escalations on cue. Every use is audited.")}</p>
      <LoadState {...load}>
        {(c) => (
          <dl className="grid gap-2 sm:grid-cols-3">
            <div><dt className="text-xs font-semibold text-muted">{x("Real time")}</dt><dd>{formatDate(c.real_utc)}</dd></div>
            <div><dt className="text-xs font-semibold text-muted">{x("Business time")}</dt><dd>{formatDate(c.business_utc)}</dd></div>
            <div><dt className="text-xs font-semibold text-muted">{x("Offset")}</dt><dd>+{c.offset_hours} h</dd></div>
          </dl>
        )}
      </LoadState>
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label htmlFor="hours" className="field-label text-sm">{x("Offset in hours (0–1440)")}</label>
          <input id="hours" className="field w-40" inputMode="decimal" value={hours} onChange={(e) => setHours(e.target.value)} />
        </div>
        <button type="button" className="btn-primary" disabled={busy} onClick={() => {
          const h = Number(hours);
          if (!Number.isFinite(h) || h < 0 || h > 1440) setMsg(x("Enter a number of hours between 0 and 1440."));
          else void setClock(h);
        }}>{x("Set clock")}</button>
        <button type="button" className="btn-secondary" disabled={busy} onClick={() => void setClock(0)}>{x("Reset to real time")}</button>
        <button type="button" className="btn-secondary" disabled={busy} onClick={() => void slaCheck()}>{x("Run SLA check now")}</button>
      </div>
      <p aria-live="polite" className="text-sm font-semibold">{msg}</p>
    </section>
  );
}

export default function FeatureFlagsPage() {
  const { x } = useStaffText();
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">{x("Feature flags & demo controls")}</h1>
      <Flags />
      <DemoClock />
    </div>
  );
}
