import { api, refreshStaffToken } from "@/services/api";
import { setCitizenMobile, setToken } from "@/lib/session";
import type { CitizenDetails, CitizenLoginOut, CitizenMe, LoginStep, Me, TokenOut } from "@/types/api";

/** Staff step 1: username + password. Returns the next step ("totp" or "enroll") and a short step token. */
export function staffLogin(username: string, password: string): Promise<LoginStep> {
  return api<LoginStep>("/auth/login", { method: "POST", body: { username, password } });
}

/** Staff step 2: 6-digit code from the authenticator app. The refresh cookie is set by the API. */
export async function staffLoginTotp(stepToken: string, code: string): Promise<void> {
  const out = await api<TokenOut>("/auth/login/totp", { method: "POST", body: { step_token: stepToken, code } });
  setToken("staff", out.access_token, out.expires_in);
}

/** First login only: get the authenticator secret / link to add to the app. */
export function staffTotpSetup(stepToken: string): Promise<{ otpauth_uri: string; secret: string }> {
  return api("/auth/totp/setup", { method: "POST", body: { step_token: stepToken } });
}

export async function staffTotpConfirm(stepToken: string, code: string): Promise<void> {
  const out = await api<TokenOut>("/auth/totp/confirm", { method: "POST", body: { step_token: stepToken, code } });
  setToken("staff", out.access_token, out.expires_in);
}

export function staffMe(): Promise<Me> {
  return api<Me>("/auth/me", { auth: "staff" });
}

/** Restore a staff session after a page reload (uses the httpOnly refresh cookie). */
export function restoreStaffSession(): Promise<boolean> {
  return refreshStaffToken();
}

export async function staffLogout(): Promise<void> {
  try {
    await api<void>("/auth/logout", { method: "POST" });
  } finally {
    setToken("staff", null);
  }
}

export function citizenOtpRequest(mobile: string, language?: string): Promise<{ message: string }> {
  return api("/auth/citizen/otp/request", { method: "POST", body: language ? { mobile, language } : { mobile } });
}

/** Known number: logged in (and the 30-day cookie is set). New number: returns the sign-up pass. */
export async function citizenOtpVerify(mobile: string, code: string): Promise<CitizenLoginOut> {
  const out = await api<CitizenLoginOut>("/auth/citizen/otp/verify", { method: "POST", body: { mobile, code } });
  if (out.access_token) {
    setCitizenMobile(mobile);
    setToken("citizen", out.access_token, out.expires_in);
  }
  return out;
}

export async function citizenRegister(signupToken: string, mobile: string, details: CitizenDetails): Promise<void> {
  const out = await api<CitizenLoginOut>("/auth/citizen/register", {
    method: "POST", body: { signup_token: signupToken, mobile, ...details },
  });
  setCitizenMobile(mobile);
  if (out.access_token) setToken("citizen", out.access_token, out.expires_in);
}

export function getMyDetails(): Promise<CitizenMe> {
  return api<CitizenMe>("/citizen/me", { auth: "citizen" });
}

export function updateMyDetails(details: CitizenDetails): Promise<CitizenMe> {
  return api<CitizenMe>("/citizen/me", { method: "PATCH", body: details, auth: "citizen" });
}

/** Ends the login on this phone (the server forgets the 30-day token too). */
export async function citizenLogout(): Promise<void> {
  try {
    await api<void>("/auth/citizen/logout", { method: "POST" });
  } catch {
    /* the token is cleared anyway */
  } finally {
    setCitizenMobile(null);
    setToken("citizen", null);
  }
}
