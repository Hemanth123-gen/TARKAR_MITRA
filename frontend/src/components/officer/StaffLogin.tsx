"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import ErrorBox from "@/components/shared/ErrorBox";
import SignInFrame, { type SignInAs } from "@/components/officer/SignInFrame";
import { ensureStaff } from "@/lib/staff-store";
import { errorDetail } from "@/services/api";
import { staffLogin, staffLoginTotp, staffTotpConfirm, staffTotpSetup } from "@/services/auth.service";

/** Only allow same-site relative paths as the post-login destination (no open redirects). */
function safeNext(next: string | null): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\") || next.startsWith("/login") || next.startsWith("/officer")) {
    return "/dashboard";
  }
  return next;
}

export default function StaffLogin() {
  const router = useRouter();
  const params = useSearchParams();
  const [as, setAs] = useState<SignInAs>(params.get("as") === "admin" ? "admin" : "officer");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [step, setStep] = useState<{ kind: "totp" | "enroll"; token: string } | null>(null);
  const [enroll, setEnroll] = useState<{ otpauth_uri: string; secret: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function done() {
    await ensureStaff(true);
    router.replace(safeNext(params.get("next")));
  }

  async function submitPassword() {
    if (username.trim().length < 3 || !password) {
      setError("Enter your username and password.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const s = await staffLogin(username.trim(), password);
      setPassword("");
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
      setError("Enter the 6-digit code from your authenticator app.");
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
        <form className="space-y-4" noValidate onSubmit={(e) => {
          e.preventDefault();
          void (step ? submitCode() : submitPassword());
        }}>
          <h2 className="text-xl font-bold">{as === "admin" ? "Admin sign in · प्रशासक लॉगिन" : "Officer sign in · अधिकारी लॉगिन"}</h2>
          {!step ? (
            <>
              <div>
                <label htmlFor="username" className="field-label">Username</label>
                <input id="username" className="field" autoComplete="username" value={username} maxLength={60}
                       onChange={(e) => setUsername(e.target.value)} />
              </div>
              <div>
                <label htmlFor="password" className="field-label">Password</label>
                <input id="password" type="password" className="field" autoComplete="current-password"
                       value={password} maxLength={128} onChange={(e) => setPassword(e.target.value)} />
              </div>
            </>
          ) : (
            <>
              {step.kind === "enroll" && enroll && (
                <div className="rounded-lg bg-saffron-50 p-3 text-sm">
                  <p className="font-semibold">First sign-in: set up 2-step login.</p>
                  <p>Add this key to your authenticator app (Google Authenticator, Aegis, FreeOTP…):</p>
                  <p className="mt-1 break-all font-mono text-base">{enroll.secret}</p>
                  <p className="mt-2 break-all text-xs text-muted">{enroll.otpauth_uri}</p>
                </div>
              )}
              <div>
                <label htmlFor="code" className="field-label">6-digit code from your authenticator app</label>
                <input id="code" className="field font-mono text-xl tracking-widest" inputMode="numeric"
                       autoComplete="one-time-code" maxLength={6} value={code} autoFocus
                       onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
              </div>
            </>
          )}
          {error && <ErrorBox message={error} />}
          <div className="flex flex-wrap gap-3">
            <button type="submit" className="btn-primary" disabled={busy}>
              {busy ? "Please wait…" : step ? "Verify code" : "Continue"}
            </button>
            {step && (
              <button type="button" className="btn-ghost" onClick={() => {
                setStep(null);
                setEnroll(null);
                setCode("");
              }}>
                Start again
              </button>
            )}
          </div>
          <p className="text-sm text-muted">Access is logged. Citizens do not need to sign in to file a complaint.</p>
          {as === "officer" && <p className="text-sm text-muted">Your department comes from your account.</p>}
        </form>
    </SignInFrame>
  );
}
