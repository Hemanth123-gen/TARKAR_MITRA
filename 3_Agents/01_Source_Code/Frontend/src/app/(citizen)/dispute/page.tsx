"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import Link from "next/link";
import { useI18n } from "@/hooks/useI18n";
import { tokenFromInput } from "@/utils/format";

/** Disputes are raised from the tracking page (proof = tracking link) or from "My complaints" (mobile OTP). */
export default function DisputePage() {
  const { t } = useI18n();
  const router = useRouter();
  const [link, setLink] = useState("");
  const [err, setErr] = useState(false);
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-brand-800">{t.disputeTitle}</h1>
      <p>{t.disputeHint}</p>
      <form className="card space-y-3" noValidate onSubmit={(e) => {
        e.preventDefault();
        const token = tokenFromInput(link);
        if (!token) setErr(true);
        else router.push(`/t/${token}`);
      }}>
        <label htmlFor="dlink" className="field-label">{t.trackByLink}</label>
        <input id="dlink" className="field" value={link} inputMode="url" autoComplete="off"
               onChange={(e) => { setLink(e.target.value); setErr(false); }} aria-invalid={err}
               aria-describedby={err ? "dlink-err" : undefined} />
        {err && <p id="dlink-err" role="alert" className="field-error">{t.linkInvalid}</p>}
        <button type="submit" className="btn-primary">{t.track}</button>
      </form>
      <Link href="/my-complaints" className="btn-secondary">{t.myComplaints}</Link>
    </div>
  );
}
