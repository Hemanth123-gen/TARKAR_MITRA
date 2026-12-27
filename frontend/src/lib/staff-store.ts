/** Who is signed in on the staff side (memory only). Restored from the refresh cookie after a reload. */
import { getToken, setToken } from "@/lib/session";
import { STAFF_SESSION_ENDED } from "@/services/api";
import { restoreStaffSession, staffLogout, staffMe } from "@/services/auth.service";
import type { Me } from "@/types/api";

export type StaffState = { status: "unknown" | "loading" | "anon" } | { status: "ready"; me: Me };

// Non-secret hint that a staff sign-in happened in this browser, so anonymous visitors do not trigger a
// pointless /auth/refresh call (and a 401 in the console). The refresh token itself stays in an httpOnly cookie.
const HINT = "tm_staff_hint";
function hasHint(): boolean {
  try {
    return window.localStorage.getItem(HINT) === "1";
  } catch {
    return true;
  }
}
export function setStaffHint(on: boolean) {
  try {
    if (on) window.localStorage.setItem(HINT, "1");
    else window.localStorage.removeItem(HINT);
  } catch {
    /* storage blocked */
  }
}

let state: StaffState = { status: "unknown" };
let pending: Promise<void> | null = null;
const listeners = new Set<() => void>();

function set(s: StaffState) {
  state = s;
  listeners.forEach((l) => l());
}

// The login ended while a page was open (refresh refused, e.g. 7 days after sign-in): show the sign-in page
// at once (StaffShell sends anonymous visitors to /officer?next=...), not an error on the current page.
if (typeof window !== "undefined") {
  window.addEventListener(STAFF_SESSION_ENDED, () => {
    if (state.status !== "ready") return;
    setStaffHint(false);
    set({ status: "anon" });
  });
}

export function staffState(): StaffState {
  return state;
}

export function subscribeStaff(l: () => void) {
  listeners.add(l);
  return () => listeners.delete(l);
}

/** Load the current staff user once (refresh cookie -> access token -> /auth/me). */
export function ensureStaff(force = false): Promise<void> {
  if (!force && (state.status === "ready" || state.status === "anon")) return Promise.resolve();
  if (pending) return pending;
  set({ status: "loading" });
  pending = (async () => {
    try {
      if (!getToken("staff") && (!hasHint() || !(await restoreStaffSession()))) {
        setStaffHint(false);
        set({ status: "anon" });
        return;
      }
      set({ status: "ready", me: await staffMe() });
      setStaffHint(true);
    } catch {
      setToken("staff", null);
      set({ status: "anon" });
    }
  })();
  // cleared after assignment: the body may finish synchronously (no await on the anonymous path)
  const mine = pending;
  void mine.finally(() => {
    if (pending === mine) pending = null;
  });
  return mine;
}

export async function signOutStaff() {
  try {
    await staffLogout();
  } catch {
    /* token is cleared anyway */
  }
  setStaffHint(false);
  set({ status: "anon" });
}
