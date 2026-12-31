import { api, refreshStaffToken } from "@/services/api";
import { setCitizenMobile, setToken } from "@/lib/session";
import type { CitizenDetails, CitizenLoginOut, CitizenMe, LoginStep, Me, TokenOut } from "@/types/api";

/** Staff step 1: username + password on the /officer or /admin page (each page accepts only its own roles). */
export async function staffLogin(username: string, password: string, portal: "officer" | "admin" = "officer"): Promise<LoginStep> {
  const s = await api<LoginStep>("/auth/login", { method: "POST", body: { username, password, portal } });
  if (s.next_step === "done" && s.access_token) setToken("staff", s.access_token, s.expires_in ?? 0);
  return s;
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

/** New citizen account: username, mobile, e-mail, password typed twice. Signed in at once (30-day cookie). */
export async function citizenSignup(body: {
  username: string; mobile: string; email: string; password: string; confirm_password: string; language: string;
}): Promise<void> {
  const out = await api<CitizenLoginOut>("/auth/citizen/signup", { method: "POST", body });
  setCitizenMobile(body.mobile);
  if (out.access_token) setToken("citizen", out.access_token, out.expires_in);
}

/** Log in: username + password + the account's mobile number (all three must match). */
export async function citizenLogin(username: string, password: string, mobile: string): Promise<void> {
  const out = await api<CitizenLoginOut>("/auth/citizen/login", { method: "POST", body: { username, password, mobile } });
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
