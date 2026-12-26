"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import TrackingView from "@/components/citizen/TrackingView";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import { useI18n } from "@/hooks/useI18n";
import { citizenError } from "@/lib/errors";
import { ApiError } from "@/services/api";
import { trackByPin } from "@/services/complaint.service";
import type { PublicView } from "@/types/api";
import { tokenFromInput } from "@/utils/format";

export default function TrackingPage() {
  const { t } = useI18n();
  const router = useRouter();
  const [link, setLink] = useState("");
  const [linkError, setLinkError] = useState<string | null>(null);
  const [gid, setGid] = useState("");
  const [pin, setPin] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<PublicView | null>(null);

  function openLink() {
    const token = tokenFromInput(link);
    if (!token) {
      setLinkError(t.linkInvalid);
      return;
    }
    router.push(`/t/${token}`);
  }

  async function lookupPin() {
    const id = gid.trim().toUpperCase();
    if (!/^GRV-\d{5,}$/.test(id) || !/^\d{6}$/.test(pin)) {
      setError(t.errValidation);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setView(await trackByPin(id, pin));
    } catch (err) {
      setError(err instanceof ApiError && err.status === 404 ? t.errNotFound : citizenError(err, t));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-brand-800">{t.trackTitle}</h1>
      <form className="card space-y-3" noValidate onSubmit={(e) => { e.preventDefault(); openLink(); }}>
        <label htmlFor="link" className="field-label">{t.trackByLink}</label>
        <input id="link" className="field" value={link} inputMode="url" autoComplete="off"
               placeholder="https://…/t/…" onChange={(e) => { setLink(e.target.value); setLinkError(null); }}
               aria-invalid={!!linkError} aria-describedby={linkError ? "link-err" : undefined} />
        {linkError && <p id="link-err" className="field-error" role="alert">{linkError}</p>}
        <button type="submit" className="btn-primary">{t.track}</button>
      </form>
      <form className="card space-y-3" noValidate onSubmit={(e) => { e.preventDefault(); void lookupPin(); }}>
        <h2 className="text-lg font-bold">{t.trackByPin}</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="gid" className="field-label">{t.ticketNumber}</label>
            <input id="gid" className="field font-mono" value={gid} placeholder={t.ticketNumberPlaceholder}
                   autoComplete="off" maxLength={20} onChange={(e) => setGid(e.target.value)} />
          </div>
          <div>
            <label htmlFor="pin" className="field-label">{t.pin}</label>
            <input id="pin" className="field font-mono" value={pin} inputMode="numeric" autoComplete="off"
                   maxLength={6} onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))} />
          </div>
        </div>
        {error && <ErrorBox message={error} />}
        {busy ? <Spinner label={t.loading} /> : <button type="submit" className="btn-primary">{t.track}</button>}
      </form>
      {view && <TrackingView view={view} proof={null} onChanged={() => void lookupPin()} />}
    </div>
  );
}
