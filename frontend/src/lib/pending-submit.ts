// Extension 05: poor connectivity. Kept only on this device (localStorage) and removed as soon as it is sent.
//  - unfinished report: the words typed (or the letter not yet sent) so the citizen can continue later
//  - pending submission: a confirmed letter that could not reach the server; it is sent again when the device is
//    back online. The server answers a repeat of the same letter with the same complaint and reference number.
import { ApiError } from "@/services/api";
import { confirmDraft } from "@/services/complaint.service";
import type { Draft, DraftConfirmIn, GrievanceCreated } from "@/types/api";

const PENDING = "tm_pending_submit_v1";
const UNFINISHED = "tm_unfinished_v1";
const KEEP_MS = 7 * 24 * 3600 * 1000; // an unfinished report is kept for 7 days

export interface Pending { draftId: string; body: DraftConfirmIn; at: number }
export interface Unfinished { text: string; at: number; draft?: Draft; words?: string; name?: string }

function read<T>(key: string): T | null {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}
function write(key: string, value: unknown | null) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify(value));
  } catch { /* private window / storage blocked: the page still works, only without resume */ }
}

export const loadPending = () => read<Pending>(PENDING);
export const savePending = (p: Pending) => write(PENDING, p);
export const clearPending = () => write(PENDING, null);

export function loadUnfinished(): Unfinished | null {
  const u = read<Unfinished>(UNFINISHED);
  if (!u || Date.now() - u.at > KEEP_MS || (!u.text.trim() && !u.draft)) return null;
  return u;
}
export const saveUnfinished = (u: Omit<Unfinished, "at">) => write(UNFINISHED, u.text.trim() || u.draft ? { ...u, at: Date.now() } : null);
export const clearUnfinished = () => write(UNFINISHED, null);

/** No connection, a timeout or the server briefly unreachable: keep it and try again later. */
export function isConnectionProblem(err: unknown): boolean {
  return err instanceof ApiError && (err.status === 0 || err.status === 502 || err.status === 503 || err.status === 504);
}

/** Try the waiting letter once. "wait" = still offline (or the first send is still being saved): try later.
 *  "gone" = the server will not take it (draft expired): the words stay in the unfinished report. */
export async function sendPending(): Promise<GrievanceCreated | "wait" | "gone" | null> {
  const p = loadPending();
  if (!p) return null;
  try {
    const created = await confirmDraft(p.draftId, p.body);
    clearPending();
    clearUnfinished();
    return created;
  } catch (err) {
    if (isConnectionProblem(err)) return "wait";
    const saving = err instanceof ApiError && err.status === 409 && String(err.detail).includes("still being saved");
    if (saving) return "wait";
    clearPending();
    return "gone";
  }
}
