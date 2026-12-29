"use client";
import { useState } from "react";
import { ensureCitizen } from "@/lib/citizen-store";
import { citizenError } from "@/lib/errors";
import { useSite, type SiteKey } from "@/lib/site-text";
import { ApiError } from "@/services/api";
import { citizenLogin, citizenSignup } from "@/services/auth.service";
import { normalizeMobile } from "@/utils/format";

const USERNAME = /^[a-z0-9._]{3,30}$/;
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** Citizen sign up (username, mobile, e-mail, new password, confirm password) shown first, then log in (username +
 *  password + mobile number). No codes. An account is needed to file a complaint. */
export default function CitizenAuthForm({ onDone, first = false, solo = false }: { onDone?: () => void; first?: boolean; solo?: boolean }) {
  const { s, t, lang } = useSite();
  const [mode, setMode] = useState<"in" | "up">("up"); // first time: create the account, then log in
  const [username, setUsername] = useState("");
  const [mobile, setMobile] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [bad, setBad] = useState<string | null>(null); // id of the field to fix

  function fail(key: SiteKey | string, field: string | null, raw = false) {
    setError(raw ? key : s(key as SiteKey));
    setBad(field);
    if (field) document.getElementById(field)?.focus();
  }

  async function submit() {
    const user = username.trim().toLowerCase();
    const m = normalizeMobile(mobile);
    if (!USERNAME.test(user)) return fail("eUser", "ca-user");
    if (mode === "up" && !m) return fail(t.errMobile, "ca-mobile", true);
    if (mode === "up" && !EMAIL.test(email.trim())) return fail("eEmail", "ca-email");
    if (mode === "up" && password.length < 8) return fail("ePw", "ca-pw");
    if (mode === "up" && password !== confirm) return fail("ePw2", "ca-pw2");
    if (mode === "in" && !password) return fail("eLogin", "ca-pw");
    if (mode === "in" && !m) return fail(t.errMobile, "ca-mobile", true);
    setBusy(true);
    setError(null);
    setBad(null);
    try {
      if (mode === "up") {
        await citizenSignup({ username: user, mobile: m!, email: email.trim(), password, confirm_password: confirm, language: lang });
      } else {
        await citizenLogin(user, password, m!);
      }
      setPassword("");
      setConfirm("");
      await ensureCitizen(true);
      onDone?.();
    } catch (err) {
      setPassword("");
      setConfirm("");
      const detail = err instanceof ApiError && typeof err.detail === "string" ? err.detail : "";
      if (err instanceof ApiError && err.status === 409) fail(detail.includes("mobile") ? "eHasAcct" : "eTaken", detail.includes("mobile") ? "ca-mobile" : "ca-user");
      else if (err instanceof ApiError && err.status === 423) fail("eLocked", null);
      else if (err instanceof ApiError && err.status === 401) fail("eLogin", null);
      else fail(citizenError(err, t), null, true);
    } finally {
      setBusy(false);
    }
  }

  const field = (id: string) => ({ id, "aria-invalid": bad === id, "aria-describedby": "ca-msg" });
  const switchTo = (next: "in" | "up") => { setMode(next); setError(null); setBad(null); setPassword(""); setConfirm(""); };

  return (
    <form className={`lf${solo ? " solo" : ""}`} noValidate onSubmit={(e) => { e.preventDefault(); if (!busy) void submit(); }}>
      <div className="ctabs" role="tablist" aria-label={s("login")}>
        <button type="button" role="tab" aria-selected={mode === "up"} onClick={() => switchTo("up")}>{s("tabUp")}</button>
        <button type="button" role="tab" aria-selected={mode === "in"} onClick={() => switchTo("in")}>{s("tabIn")}</button>
      </div>
      <h3>{mode === "in" ? s(solo ? "mineLogin" : "login") : s("tabUp")}</h3>
      <p>{s(mode === "in" ? "lp" : "upP")}</p>

      <div className="lgrid">
        <div>
          <label htmlFor="ca-user">{s("uname")}</label>
          <input {...field("ca-user")} className="box" autoComplete="username" autoCapitalize="none" spellCheck={false} maxLength={30}
                 value={username} placeholder={mode === "up" ? s("unameH") : undefined} onChange={(e) => { setUsername(e.target.value); setError(null); }} />
        </div>
        {mode === "in" && (
          <div>
            <label htmlFor="ca-pw">{s("pw")}</label>
            <input {...field("ca-pw")} className="box" type="password" autoComplete="current-password" maxLength={128} value={password}
                   onChange={(e) => { setPassword(e.target.value); setError(null); }} />
          </div>
        )}
        <div className={mode === "in" ? "full" : undefined}>
          <label htmlFor="ca-mobile">{s("mob")}</label>
          <div className="tel">
            <span>+91</span>
            <input {...field("ca-mobile")} inputMode="numeric" autoComplete="tel-national" maxLength={16} value={mobile}
                   onChange={(e) => { setMobile(e.target.value); setError(null); }} />
          </div>
        </div>
        {mode === "up" && (
          <>
            <div className="full">
              <label htmlFor="ca-email">{s("emailL")}</label>
              <input {...field("ca-email")} className="box" type="email" autoComplete="email" maxLength={120} value={email}
                     placeholder={s("emailH")} onChange={(e) => { setEmail(e.target.value); setError(null); }} />
            </div>
            <div>
              <label htmlFor="ca-pw">{s("pwNew")}</label>
              <input {...field("ca-pw")} className="box" type="password" autoComplete="new-password" maxLength={128} value={password}
                     placeholder={s("pwH")} onChange={(e) => { setPassword(e.target.value); setError(null); }} />
            </div>
            <div>
              <label htmlFor="ca-pw2">{s("pw2")}</label>
              <input {...field("ca-pw2")} className="box" type="password" autoComplete="new-password" maxLength={128} value={confirm}
                     onChange={(e) => { setConfirm(e.target.value); setError(null); }} />
            </div>
          </>
        )}
      </div>

      <p id="ca-msg" role="status" className={`msg${error ? " bad" : ""}`}>{error ?? ""}</p>
      <button className="bt" type="submit" disabled={busy}>{busy ? t.loading : s(mode === "in" ? "enter" : "doUp")}</button>
      {first && <p className="first">{s("needAcc")}</p>}
    </form>
  );
}
