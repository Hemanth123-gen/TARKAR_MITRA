"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import Icon from "@/components/site/Icon";
import { citizenError } from "@/lib/errors";
import { useSite } from "@/lib/site-text";
import { citizenOtpRequest, citizenOtpVerify } from "@/services/auth.service";
import { normalizeMobile } from "@/utils/format";

/** Citizen login: mobile number, then the code from the SMS. `first`: also offer the way in for a first complaint. */
export default function OtpForm({ onDone, first = false, solo = false }: { onDone?: () => void; first?: boolean; solo?: boolean }) {
  const { s, t } = useSite();
  const [mobile, setMobile] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mobileBox = useRef<HTMLInputElement>(null);
  const codeBox = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (sent) codeBox.current?.focus();
  }, [sent]);

  async function submit() {
    const m = normalizeMobile(mobile);
    if (!m) {
      setError(t.errMobile);
      mobileBox.current?.focus();
      return;
    }
    if (sent && !/^\d{6}$/.test(code)) {
      setError(t.errValidation);
      codeBox.current?.focus();
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (sent) {
        await citizenOtpVerify(m, code);
        onDone?.();
      } else {
        await citizenOtpRequest(m);
        setSent(true);
      }
    } catch (err) {
      const text = citizenError(err, t);
      setError(sent && text === t.errAuth ? t.errValidation : text);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className={`lf${solo ? " solo" : ""}`} noValidate onSubmit={(e) => { e.preventDefault(); if (!busy) void submit(); }}>
      <h3>{s(solo ? "mineLogin" : "login")}</h3>
      <p>{s("lp")}</p>
      <label htmlFor="mobile-login">{s("mob")}</label>
      <div className="tel">
        <span>+91</span>
        <input id="mobile-login" ref={mobileBox} inputMode="numeric" autoComplete="tel-national" maxLength={16} value={mobile} readOnly={sent}
               aria-invalid={!!error && !sent} aria-describedby="login-msg" onChange={(e) => { setMobile(e.target.value); setError(null); }} />
      </div>
      {sent && (
        <>
          <label htmlFor="code-login">{s("code")}</label>
          <input id="code-login" ref={codeBox} className="otp" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code}
                 aria-invalid={!!error} aria-describedby="login-msg" onChange={(e) => { setCode(e.target.value.replace(/\D/g, "")); setError(null); }} />
        </>
      )}
      <p id="login-msg" role="status" className={`msg${error ? " bad" : ""}`}>{error ?? (sent ? t.codeSent : t.loginIntro)}</p>
      <button className="bt" type="submit" disabled={busy}>{busy ? t.loading : s(sent ? "enter" : "getc")}</button>
      {sent && <button type="button" className="first" onClick={() => { setSent(false); setCode(""); setError(null); }}>{t.back}</button>}
      {first && !sent && <Link className="first" href="/chat"><Icon name="mic" />{s("first")}</Link>}
    </form>
  );
}
