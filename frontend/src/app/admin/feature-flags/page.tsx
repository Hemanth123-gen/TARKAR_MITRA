"use client";
import { useState } from "react";
import LoadState from "@/components/shared/LoadState";
import { useLoad } from "@/hooks/useLoad";
import { useMe } from "@/hooks/useMe";
import { api, ApiError, errorDetail } from "@/services/api";
import type { FeatureFlag } from "@/types/api";
import { formatDate } from "@/utils/format";

function Flags() {
  const me = useMe();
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
      setMsg(`${out.key} is now ${out.enabled ? "ON" : "OFF"} (audited, sent to OPA).`);
      load.reload();
    } catch (err) {
      setMsg(errorDetail(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="space-y-3" aria-labelledby="flags-h">
      <h2 id="flags-h" className="text-xl font-bold">Feature flags</h2>
      <p className="text-sm text-muted">
        One-click on/off for optional features. {canEdit ? "Every change is audited." : "Only an administrator can switch flags."} Flags can never
        override a safety rule (they are not read by the route / status / access policies).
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
                  {f.updated_at && <p className="text-xs text-muted">Last change {formatDate(f.updated_at)}</p>}
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={f.enabled}
                  aria-label={`${f.key}: ${f.enabled ? "on" : "off"}`}
                  disabled={!canEdit || busy === f.key}
                  onClick={() => void toggle(f)}
                  className={`btn min-w-28 ${f.enabled ? "bg-brand-600 text-white hover:bg-brand-700" : "border-2 border-gray-400 bg-white text-ink"}`}
                >
                  {busy === f.key ? "…" : f.enabled ? "ON" : "OFF"}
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
  const load = useLoad(() => api<Clock>("/demo/clock", { auth: "staff" }));
  const [hours, setHours] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  async function setClock(h: number) {
    setBusy(true);
    setMsg(null);
    try {
      await api("/demo/clock", { method: "PUT", auth: "staff", body: { offset_hours: h } });
      setMsg(`Business clock set to +${h} h.`);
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
      setMsg(`SLA check: ${r.scanned} scanned, ${r.warnings} warnings, ${r.escalations} escalations.`);
    } catch (err) {
      setMsg(errorDetail(err));
    } finally {
      setBusy(false);
    }
  }

  if (load.error instanceof ApiError && load.error.status === 404) {
    return <p className="card text-muted">Demo controls are switched off (not in demo mode).</p>;
  }
  return (
    <section className="card space-y-3" aria-labelledby="clock-h">
      <h2 id="clock-h" className="text-xl font-bold">Demo clock (demo mode only)</h2>
      <p className="text-sm text-muted">Move the business clock forward to show SLA warnings and escalations on cue. Every use is audited.</p>
      <LoadState {...load}>
        {(c) => (
          <dl className="grid gap-2 sm:grid-cols-3">
            <div><dt className="text-xs font-semibold text-muted">Real time</dt><dd>{formatDate(c.real_utc)}</dd></div>
            <div><dt className="text-xs font-semibold text-muted">Business time</dt><dd>{formatDate(c.business_utc)}</dd></div>
            <div><dt className="text-xs font-semibold text-muted">Offset</dt><dd>+{c.offset_hours} h</dd></div>
          </dl>
        )}
      </LoadState>
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label htmlFor="hours" className="field-label text-sm">Offset in hours (0–1440)</label>
          <input id="hours" className="field w-40" inputMode="decimal" value={hours} onChange={(e) => setHours(e.target.value)} />
        </div>
        <button type="button" className="btn-primary" disabled={busy} onClick={() => {
          const h = Number(hours);
          if (!Number.isFinite(h) || h < 0 || h > 1440) setMsg("Enter a number of hours between 0 and 1440.");
          else void setClock(h);
        }}>Set clock</button>
        <button type="button" className="btn-secondary" disabled={busy} onClick={() => void setClock(0)}>Reset to real time</button>
        <button type="button" className="btn-secondary" disabled={busy} onClick={() => void slaCheck()}>Run SLA check now</button>
      </div>
      <p aria-live="polite" className="text-sm font-semibold">{msg}</p>
    </section>
  );
}

export default function FeatureFlagsPage() {
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Feature flags & demo controls</h1>
      <Flags />
      <DemoClock />
    </div>
  );
}
