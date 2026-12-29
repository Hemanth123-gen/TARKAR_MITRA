"use client";
// Extension 04: before / after repair photos and their check. Shows what matched, what looks suspicious and what is
// uncertain. Doubtful evidence goes to a person; an AI check alone never proves a repair.
import { useEffect, useState } from "react";
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { api, errorDetail } from "@/services/api";
import { getToken } from "@/lib/session";
import { formatDate } from "@/utils/format";

export interface EvidenceCheck {
  id: number; grievance_id: string; after_photo_id: number; verdict: "PLAUSIBLE" | "NEEDS_REVIEW";
  matched: string[]; suspicious: string[]; uncertain: string[];
  ai: { before_shows: string; after_shows: string; what_changed: string; model: string } | null;
  review_status: "PENDING" | "ACCEPTED" | "MORE_EVIDENCE" | "REJECTED" | "NOT_NEEDED"; review_note: string | null; created_at: string;
}
interface Photo { id: number; kind: "BEFORE" | "AFTER"; uploaded_at: string; taken_at: string | null; has_gps: boolean; unclear: string[] }
interface CaseEvidence { evidence_mode: string | null; photos: Photo[]; checks: EvidenceCheck[]; blockers: string[] }

const REVIEW_TEXT: Record<EvidenceCheck["review_status"], string> = {
  PENDING: "Waiting for a human reviewer", ACCEPTED: "Accepted by a reviewer", MORE_EVIDENCE: "Reviewer asked for more evidence",
  REJECTED: "Rejected by a reviewer", NOT_NEEDED: "No review needed",
};

/** A protected photo: fetched with the staff login (never a public URL), shown from a local object URL. */
export function StaffPhoto({ id, alt }: { id: number; alt: string }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    let url: string | null = null;
    let live = true;
    const token = getToken("staff");
    fetch(`/api/v1/evidence/photos/${id}/image`, { headers: token ? { Authorization: `Bearer ${token}` } : {} })
      .then((r) => (r.ok ? r.blob() : null))
      .then((b) => { if (b && live) { url = URL.createObjectURL(b); setSrc(url); } })
      .catch(() => undefined);
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [id]);
  // a private blob: URL from the staff-only endpoint; next/image cannot optimise it (and must not cache it)
  // eslint-disable-next-line @next/next/no-img-element
  return src ? <img src={src} alt={alt} className="h-40 w-full rounded-lg object-cover" /> : <div className="h-40 w-full animate-pulse rounded-lg bg-gray-100" />;
}

export function CheckResult({ c }: { c: EvidenceCheck }) {
  const { x } = useStaffText();
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <span className={`rounded px-2 py-0.5 text-xs font-bold ${c.verdict === "PLAUSIBLE" ? "bg-green-700 text-white" : "bg-saffron-100 text-saffron-900"}`}>
          {x(c.verdict === "PLAUSIBLE" ? "Plausible repair (not proof)" : "Needs a human review")}
        </span>
        <span className="text-sm">{x(REVIEW_TEXT[c.review_status])}{c.review_note ? ` — ${c.review_note}` : ""}</span>
      </div>
      {c.matched.length > 0 && <div><p className="font-semibold text-green-800">{x("What matched")}</p><ul className="ml-5 list-disc text-sm">{c.matched.map((m) => <li key={m}>{m}</li>)}</ul></div>}
      {c.suspicious.length > 0 && <div><p className="font-semibold text-red-800">{x("What looks suspicious")}</p><ul className="ml-5 list-disc text-sm">{c.suspicious.map((m) => <li key={m}>{m}</li>)}</ul></div>}
      {c.uncertain.length > 0 && <div><p className="font-semibold text-saffron-800">{x("What is uncertain")}</p><ul className="ml-5 list-disc text-sm">{c.uncertain.map((m) => <li key={m}>{m}</li>)}</ul></div>}
      <p className="text-xs text-muted">{x("An AI or rule check alone never proves that a repair happened.")}</p>
    </div>
  );
}

function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",")[1] ?? "");
    r.onerror = () => reject(r.error);
    r.readAsDataURL(file);
  });
}

export default function EvidencePanel({ id, version }: { id: string; version: number }) {
  const { x, lang } = useStaffText();
  const [tick, setTick] = useState(0);
  const { data } = useLoad(() => api<CaseEvidence>(`/evidence/cases/${encodeURIComponent(id)}`, { auth: "staff" }).catch(() => null), `${id}:${version}:${tick}`);
  const [kind, setKind] = useState<"BEFORE" | "AFTER">("BEFORE");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  if (!data) return null;

  async function upload(file: File | undefined) {
    if (!file) return;
    setBusy(true); setMsg(null);
    try {
      if (file.size > 6 * 1024 * 1024) throw new Error(x("The photo is larger than 6 MB."));
      await api(`/evidence/cases/${encodeURIComponent(id)}`, { method: "POST", auth: "staff", timeoutMs: 120000, body: { kind, image_base64: await toBase64(file) } });
      setTick((n) => n + 1);
    } catch (e) {
      setMsg(e instanceof Error && !("status" in e) ? e.message : errorDetail(e));
    } finally {
      setBusy(false);
    }
  }
  const latest = data.checks[0];
  return (
    <section className="card space-y-3" aria-labelledby="ev-h">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="ev-h" className="text-lg font-bold">{x("Repair photos")}</h2>
        {data.evidence_mode && <span className="rounded-lg bg-brand-50 px-2 py-0.5 text-sm font-semibold text-brand-800">{x(data.evidence_mode === "before_after" ? "Before and after photos needed" : "Officer work note needed")}</span>}
      </div>
      {data.blockers.length > 0 && <p className="rounded-lg bg-saffron-50 p-2 text-sm font-semibold text-saffron-800">{x("Cannot be marked resolved yet")}: {data.blockers.join(" ")}</p>}
      {data.photos.length > 0 && (
        <ul className="grid gap-3 sm:grid-cols-3">{data.photos.map((p) => (
          <li key={p.id} className="space-y-1">
            <StaffPhoto id={p.id} alt={x(p.kind === "BEFORE" ? "Before photo {n}" : "After photo {n}", { n: p.id })} />
            <p className="text-sm"><b>{x(p.kind === "BEFORE" ? "Before" : "After")} #{p.id}</b> · {p.taken_at ? x("taken {d}", { d: formatDate(p.taken_at, lang) }) : x("no time in photo")} · {p.has_gps ? x("GPS") : x("no GPS")}</p>
          </li>
        ))}</ul>
      )}
      {latest && <CheckResult c={latest} />}
      <div className="flex flex-wrap items-center gap-2">
        <select className="field w-auto" aria-label={x("Photo type")} value={kind} onChange={(e) => setKind(e.target.value as "BEFORE" | "AFTER")}>
          <option value="BEFORE">{x("Before the repair")}</option>
          <option value="AFTER">{x("After the repair")}</option>
        </select>
        <label className="btn-secondary btn-sm cursor-pointer">
          {busy ? x("Checking…") : x("Add photo")}
          <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" disabled={busy} onChange={(e) => { void upload(e.target.files?.[0]); e.target.value = ""; }} />
        </label>
        <span className="text-xs text-muted">{x("JPEG, PNG or WebP, up to 6 MB. Location and time are read, then removed from the stored copy.")}</span>
      </div>
      <p aria-live="polite" className="text-sm font-semibold text-red-700">{msg}</p>
    </section>
  );
}
