"use client";
import { useState } from "react";
import TrackingView from "@/components/citizen/TrackingView";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import { useI18n } from "@/hooks/useI18n";
import { useHasToken } from "@/hooks/useSession";
import { useLoad } from "@/hooks/useLoad";
import { citizenError } from "@/lib/errors";
import { citizenLogout, citizenOtpRequest, citizenOtpVerify } from "@/services/auth.service";
import { myGrievances } from "@/services/complaint.service";
import { normalizeMobile } from "@/utils/format";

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

function MyList() {
  const { t } = useI18n();
  const { data: items, error, reload } = useLoad(myGrievances);
  if (error && !items) return <ErrorBox message={citizenError(error, t)} onRetry={reload} retryLabel={t.retry} />;
  if (!items) return <Spinner label={t.loading} />;
  return (
    <div className="space-y-6">
      <button type="button" className="btn-secondary btn-sm" onClick={citizenLogout}>{t.logout}</button>
      {items.length === 0 && <p className="card">{t.noComplaints}</p>}
      {items.map((v) => (
        <TrackingView key={v.grievance_id} view={v} proof="citizen" onChanged={reload} />
      ))}
    </div>
  );
}

export default function MyComplaintsPage() {
  const { t } = useI18n();
  const loggedIn = useHasToken("citizen");
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-brand-800">{t.loginTitle}</h1>
      {loggedIn ? <MyList /> : <OtpLogin />}
    </div>
  );
}
