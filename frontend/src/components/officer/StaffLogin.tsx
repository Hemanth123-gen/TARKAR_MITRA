"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import ErrorBox from "@/components/shared/ErrorBox";
import SignInFrame, { type SignInAs } from "@/components/officer/SignInFrame";
import { useStaffText } from "@/lib/staff-text";
import { ensureStaff } from "@/lib/staff-store";
import { errorDetail } from "@/services/api";
import { staffLogin, staffLoginTotp, staffTotpConfirm, staffTotpSetup } from "@/services/auth.service";

/** Only allow same-site relative paths as the post-login destination (no open redirects). */
function safeNext(next: string | null, home: string): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\") || next.startsWith("/login") || next.startsWith("/officer")) {
    return home;
  }
  return next;
}

/** Staff sign in. /officer = officers, sensitive officer, supervisor; /admin = the admin account only (the
 *  server refuses the wrong role on each page). The switch at the top moves between the two addresses. */
export default function StaffLogin({ portal = "officer" }: { portal?: SignInAs }) {
  const router = useRouter();
  const { x } = useStaffText();
  const params = useSearchParams();
  const as = portal;
  const setAs = (next: SignInAs) => { if (next !== portal) router.push(next === "admin" ? "/admin" : "/officer"); };
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [step, setStep] = useState<{ kind: "totp" | "enroll"; token: string } | null>(null);
  const [enroll, setEnroll] = useState<{ otpauth_uri: string; secret: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function done() {
    await ensureStaff(true);
    router.replace(safeNext(params.get("next"), portal === "admin" ? "/admin" : "/dashboard"));
  }

  async function submitPassword() {
    if (username.trim().length < 3 || !password) {
      setError(x("Enter your username and password."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const s = await staffLogin(username.trim(), password, portal);
      setPassword("");
      if (s.next_step === "done") { // 2-step code switched off: signed in with the password
        await done();
        return;
      }
      setStep({ kind: s.next_step, token: s.step_token });
      if (s.next_step === "enroll") setEnroll(await staffTotpSetup(s.step_token));
    } catch (err) {
      setPassword("");
      setError(errorDetail(err));
    } finally {
      setBusy(false);
    }
  }

  async function submitCode() {
    if (!step || !/^\d{6}$/.test(code)) {
      setError(x("Enter the 6-digit code from your authenticator app."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (step.kind === "totp") await staffLoginTotp(step.token, code);
      else await staffTotpConfirm(step.token, code);
      await done();
    } catch (err) {
      setError(errorDetail(err));
      setCode("");
      setBusy(false);
    }
  }

  return (
    <SignInFrame as={as} onChange={setAs}>
        <form className="signin-card" noValidate onSubmit={(e) => {
          e.preventDefault();
          void (step ? submitCode() : submitPassword());
        }}>
          <h2>{x(step ? "Enter your 2-step code" : "Sign in with your staff account")}</h2>
          {!step ? (
            <>
              <label htmlFor="username">{x("Username")}</label>
              <input id="username" autoComplete="username" autoCapitalize="none" spellCheck={false} value={username} maxLength={60}
                     placeholder={as === "admin" ? "admin" : "e.g. officer.water"} onChange={(e) => setUsername(e.target.value)} />
              <label htmlFor="password">{x("Password")}</label>
              <input id="password" type="password" autoComplete="current-password"
                     value={password} maxLength={128} onChange={(e) => setPassword(e.target.value)} />
            </>
          ) : (
            <>
              {step.kind === "enroll" && enroll && (
                <div className="signin-note">
                  <p><b>{x("First sign-in: set up 2-step login.")}</b> {x("Add this key to your authenticator app:")}</p>
                  <p className="signin-key">{enroll.secret}</p>
                </div>
              )}
              <label htmlFor="code">{x("6-digit code from your authenticator app")}</label>
              <input id="code" className="signin-code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} autoFocus
                     onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
            </>
          )}
          {error && <div className="signin-error"><ErrorBox message={error} /></div>}
          <button type="submit" className="signin-btn" disabled={busy}>
            {x(busy ? "Please wait…" : step ? "Verify code" : "Sign in")}
          </button>
          {step && (
            <button type="button" className="signin-again" onClick={() => { setStep(null); setEnroll(null); setCode(""); }}>
              {x("Start again")}
            </button>
          )}
        </form>
    </SignInFrame>
  );
}
