"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import DetailsForm from "@/components/citizen/DetailsForm";
import Icon from "@/components/site/Icon";
import { citizenState, ensureCitizen } from "@/lib/citizen-store";
import { citizenError } from "@/lib/errors";
import { useSite } from "@/lib/site-text";
import { citizenOtpRequest, citizenOtpVerify } from "@/services/auth.service";
import { normalizeMobile } from "@/utils/format";

/** Citizen login / sign-up: mobile number, then the code from the SMS (once: the phone then stays logged in
 *  30 days). A new number creates its account (name, age 18+, gender, language); a number that filed complaints
 *  before completes its details once. `first`: also offer the way in for a first complaint without an account. */
export default function OtpForm({ onDone, first = false, solo = false }: { onDone?: () => void; first?: boolean; solo?: boolean }) {
  const { s, t, lang } = useSite();
  const [step, setStep] = useState<{ kind: "signup"; token: string; mobile: string } | { kind: "complete" } | null>(null);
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
        const out = await citizenOtpVerify(m, code);
        if (out.needs_signup && out.signup_token) {
          setStep({ kind: "signup", token: out.signup_token, mobile: m });
        } else {
          await ensureCitizen(true);
          if (out.needs_details) setStep({ kind: "complete" });
          else onDone?.();
        }
      } else {
        await citizenOtpRequest(m, lang);
        setSent(true);
      }
    } catch (err) {
      const text = citizenError(err, t);
      setError(sent && text === t.errAuth ? t.errValidation : text);
    } finally {
      setBusy(false);
    }
  }

  if (step) {
    const me = citizenState();
    return (
      <div className={`lf${solo ? " solo" : ""}`}>
        {step.kind === "signup"
          ? <DetailsForm flat mode="signup" mobile={step.mobile} signupToken={step.token} onDone={onDone} />
          : <DetailsForm flat mode="complete" onDone={onDone}
                         initial={me.status === "ready" ? { name: me.me.name, language: me.me.language as "mr" | "hi" | "en" } : undefined} />}
      </div>
    );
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
