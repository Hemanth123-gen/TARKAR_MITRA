/** Who is logged in on the citizen side (memory only). Restored from the 30-day cookie after a reload. */
import { getToken, setCitizenMobile, setToken } from "@/lib/session";
import { CITIZEN_SESSION_ENDED, refreshCitizenToken } from "@/services/api";
import { citizenLogout, getMyDetails } from "@/services/auth.service";
import type { CitizenMe } from "@/types/api";

export type CitizenState = { status: "unknown" | "loading" | "anon" } | { status: "ready"; me: CitizenMe };

// Non-secret hint that a citizen logged in on this phone, so other visitors do not trigger a pointless refresh call.
const HINT = "tm_citizen_hint";
function hasHint(): boolean {
  try {
    return window.localStorage.getItem(HINT) === "1";
  } catch {
    return true;
  }
}
function setHint(on: boolean) {
  try {
    if (on) window.localStorage.setItem(HINT, "1");
    else window.localStorage.removeItem(HINT);
  } catch {
    /* storage blocked */
  }
}

let state: CitizenState = { status: "unknown" };
let pending: Promise<void> | null = null;
const listeners = new Set<() => void>();
function set(s: CitizenState) {
  state = s;
  listeners.forEach((l) => l());
}

export const citizenState = (): CitizenState => state;
export function subscribeCitizen(l: () => void) {
  listeners.add(l);
  return () => listeners.delete(l);
}

/** Load the logged-in citizen once (cookie -> citizen token -> /citizen/me). force: after login or an edit. */
export function ensureCitizen(force = false): Promise<void> {
  if (!force && (state.status === "ready" || state.status === "anon")) return Promise.resolve();
  if (pending) return pending;
  if (state.status !== "ready") set({ status: "loading" });
  pending = (async () => {
    try {
      if (!getToken("citizen") && (!hasHint() || !(await refreshCitizenToken()))) {
        setHint(false);
        set({ status: "anon" });
        return;
      }
      const me = await getMyDetails();
      if (me.full_mobile) setCitizenMobile(me.full_mobile); // filled in on a new complaint
      setHint(true);
      set({ status: "ready", me });
    } catch {
      setToken("citizen", null);
      set({ status: "anon" });
    }
  })();
  const mine = pending;
  void mine.finally(() => {
    if (pending === mine) pending = null;
  });
  return mine;
}

export function setCitizenMe(me: CitizenMe) {
  setHint(true);
  set({ status: "ready", me });
}

export async function signOutCitizen() {
  await citizenLogout();
  setHint(false);
  set({ status: "anon" });
}

// The 30-day login ended while a page was open: show the login, not an error.
if (typeof window !== "undefined") {
  window.addEventListener(CITIZEN_SESSION_ENDED, () => {
    if (state.status !== "ready") return;
    setHint(false);
    set({ status: "anon" });
  });
}
