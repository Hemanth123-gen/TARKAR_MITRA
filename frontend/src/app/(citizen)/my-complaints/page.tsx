"use client";
import Link from "next/link";
import { useState } from "react";
import TrackingView from "@/components/citizen/TrackingView";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import StatusBadge from "@/components/shared/StatusBadge";
import { useI18n } from "@/hooks/useI18n";
import { useHasToken } from "@/hooks/useSession";
import { useLoad } from "@/hooks/useLoad";
import { citizenError } from "@/lib/errors";
import { homeText } from "@/lib/home-text";
import { citizenLogout, citizenOtpRequest, citizenOtpVerify } from "@/services/auth.service";
import { myGrievances } from "@/services/complaint.service";
import type { StatusName } from "@/types/api";
import { formatDate, normalizeMobile } from "@/utils/format";

function OtpLogin() {
  const { t } = useI18n();
  const [mobile, setMobile] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function request() {
    const m = normalizeMobile(mobile);
    if (!m) {
      setError(t.errMobile);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await citizenOtpRequest(m);
      setSent(true);
    } catch (err) {
      setError(citizenError(err, t));
    } finally {
      setBusy(false);
    }
  }

  async function verify() {
    const m = normalizeMobile(mobile);
    if (!m || !/^\d{6}$/.test(code)) {
      setError(t.errValidation);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await citizenOtpVerify(m, code);
    } catch (err) {
      setError(citizenError(err, t) === t.errAuth ? t.errValidation : citizenError(err, t));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card space-y-4" noValidate onSubmit={(e) => { e.preventDefault(); void (sent ? verify() : request()); }}>
      <p>{t.loginIntro}</p>
      <div>
        <label htmlFor="omobile" className="field-label">{t.mobile}</label>
        <input id="omobile" className="field" inputMode="numeric" autoComplete="tel-national" maxLength={16}
               value={mobile} disabled={sent} onChange={(e) => setMobile(e.target.value)} />
      </div>
      {sent && (
        <div>
          <p role="status" className="mb-3 rounded-lg bg-brand-50 p-3">{t.codeSent}</p>
          <label htmlFor="ocode" className="field-label">{t.code}</label>
          <input id="ocode" className="field font-mono text-xl tracking-widest" inputMode="numeric"
                 autoComplete="one-time-code" maxLength={6} value={code}
                 onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
        </div>
      )}
      {error && <ErrorBox message={error} />}
      {busy ? <Spinner label={t.loading} /> : (
        <div className="flex flex-wrap gap-3">
          <button type="submit" className="btn-primary">{sent ? t.verify : t.sendCode}</button>
          {sent && <button type="button" className="btn-ghost" onClick={() => { setSent(false); setCode(""); }}>{t.back}</button>}
        </div>
      )}
    </form>
  );
}

const STEP: Record<StatusName, number> = {
  SUBMITTED: 1, HUMAN_REVIEW: 1, ROUTED: 2, REOPENED: 2, ASSIGNED: 3, IN_PROGRESS: 3, RESOLVED: 4, CLOSED: 5,
};

/** Status of every complaint; pressing one shows its details (beside the list, or under the card on a phone). */
function MyList() {
  const { t, lang } = useI18n();
  const w = homeText(lang);
  const { data: items, error, reload } = useLoad(myGrievances);
  const [kind, setKind] = useState<"all" | "open" | "closed">("all");
  const [picked, setPicked] = useState<string | null | undefined>(undefined); // undefined = nothing chosen yet
  if (error && !items) return <ErrorBox message={citizenError(error, t)} onRetry={reload} retryLabel={t.retry} />;
  if (!items) return <Spinner label={t.loading} />;
  const ask = items.filter((v) => v.can_confirm_resolution);
  const list = items.filter((v) => kind === "all" || (v.status === "CLOSED") === (kind === "closed"));
  const chosen = picked === null ? null : list.find((v) => v.grievance_id === picked) ?? ask.find((v) => list.includes(v)) ?? list[0];
  const kinds = [["all", w("All")], ["open", w("Open")], ["closed", w("Closed")]] as const;
  return (
    <div className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2">
        <Link href="/chat" className="flex min-h-32 flex-col justify-center rounded-3xl bg-brand-600 p-6 text-white no-underline">
          <span className="text-2xl font-bold">{t.fileComplaint}</span><span>{t.fileComplaintHint}</span></Link>
        {ask.length > 0 ? (
          <button type="button" onClick={() => { setKind("all"); setPicked(ask[0].grievance_id); }} className="min-h-32 cursor-pointer rounded-3xl bg-[#0b3537] p-6 text-left text-white">
            <b className="block text-5xl font-semibold text-saffron-500">{ask.length}</b><span className="font-semibold">{w("complaint needs your answer")}</span></button>
        ) : (
          <div className="min-h-32 rounded-3xl bg-[#0b3537] p-6 text-white">
            <b className="block text-5xl font-semibold text-saffron-500">{items.filter((v) => v.status !== "CLOSED").length}</b><span className="font-semibold">{w("complaints are open")}</span></div>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {kinds.map(([k, label]) => (
          <button key={k} type="button" aria-pressed={kind === k} onClick={() => { setKind(k); setPicked(undefined); }}
                  className={`min-h-11 cursor-pointer rounded-xl px-4 font-semibold ${kind === k ? "bg-ink text-white" : "bg-white"}`}>{label}</button>
        ))}
        <button type="button" className="btn-ghost btn-sm ml-auto" onClick={citizenLogout}>{t.logout}</button>
      </div>
      {list.length === 0 && <p className="card">{items.length ? w("Nothing here now.") : t.noComplaints}</p>}
      <div className="lg:relative lg:grid lg:grid-cols-[5fr_7fr] lg:gap-4">
        <ul className="space-y-3">
          {list.map((v) => {
            const on = v === chosen;
            return (
              <li key={v.grievance_id}>
                <button type="button" aria-expanded={on} onClick={() => setPicked(on ? null : v.grievance_id)}
                        className={`w-full cursor-pointer space-y-2 rounded-3xl border-[3px] bg-white p-5 text-left ${on ? "border-ink" : "border-transparent"}`}>
                  <span className="flex items-center justify-between gap-2"><span className="text-sm text-muted">{v.grievance_id}</span><StatusBadge status={v.status} /></span>
                  <span className="block text-xl font-semibold" lang="en">{v.subcategory ?? v.category ?? v.grievance_id}</span>
                  <span className="flex gap-1" aria-hidden="true">{[1, 2, 3, 4, 5].map((n) => <i key={n} className={`h-2 flex-1 rounded ${n <= STEP[v.status] ? "bg-[#0b6e6a]" : "bg-gray-200"}`} />)}</span>
                  <span className="block text-sm text-muted">{t.submittedOn}: {formatDate(v.submitted_at, lang, false)}</span>
                </button>
                {on && <div className="mt-3 lg:hidden"><TrackingView view={v} proof="citizen" onChanged={reload} /></div>}
              </li>
            );
          })}
        </ul>
        {chosen && <div className="hidden lg:block"><TrackingView key={chosen.grievance_id} view={chosen} proof="citizen" onChanged={reload} /></div>}
      </div>
    </div>
  );
}

export default function MyComplaintsPage() {
  const { t } = useI18n();
  const loggedIn = useHasToken("citizen");
  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-semibold sm:text-4xl">{loggedIn ? t.myComplaints : t.loginTitle}</h1>
      {loggedIn ? <MyList /> : <div className="max-w-xl"><OtpLogin /></div>}
    </div>
  );
}
