import { api, newIdempotencyKey } from "@/services/api";
import type { Lang } from "@/lib/i18n";
import type {
  AlertRow, Bottlenecks, Category, Department, Draft, DraftConfirmIn, DuplicatesOut, GrievanceCreated, Hotspots, IncidentGroup,
  PublicView, StaffView, StatusName, TimelineRow,
} from "@/types/api";

// ---------- citizen ----------
export function createDraft(text: string, language: Lang, channel: "TEXT" | "VOICE" = "TEXT"): Promise<Draft> {
  // The AI drafting step can take a while on the CPU backup (its own limit is 90 s on the server); allow 120 s.
  return api<Draft>("/grievances/draft", { method: "POST", body: { text, language, channel }, auth: "citizen", timeoutMs: 120000 });
}

export function confirmDraft(draftId: string, body: DraftConfirmIn): Promise<GrievanceCreated> {
  return api<GrievanceCreated>(`/grievances/draft/${encodeURIComponent(draftId)}/confirm`, {
    method: "POST", body, auth: "citizen", timeoutMs: 120000,
  });
}

export function trackByToken(token: string): Promise<PublicView> {
  return api<PublicView>(`/status/track/${encodeURIComponent(token)}`);
}

export function trackByPin(grievanceId: string, pin: string): Promise<PublicView> {
  return api<PublicView>("/status/track/pin", { method: "POST", body: { grievance_id: grievanceId, pin } });
}

export function myGrievances(): Promise<PublicView[]> {
  return api<PublicView[]>("/grievances/mine", { auth: "citizen" });
}

/** "Is it fixed?" Proof of ownership: the tracking token, or the citizen OTP token (Authorization header). */
export function sendFeedback(gid: string, fixed: boolean, opts: { token?: string; comment?: string }) {
  return api<{ grievance_id: string; status: StatusName; status_label: string }>(
    `/grievances/${encodeURIComponent(gid)}/feedback`,
    {
      method: "POST",
      auth: opts.token ? "none" : "citizen",
      body: { tracking_token: opts.token ?? null, fixed, comment: opts.comment || null },
    },
  );
}

export function sendDispute(gid: string, reason: string, opts: { token?: string }) {
  return api<{ grievance_id: string; status: StatusName; escalation_level: number }>(
    `/grievances/${encodeURIComponent(gid)}/dispute`,
    { method: "POST", auth: opts.token ? "none" : "citizen", body: { tracking_token: opts.token ?? null, reason } },
  );
}

// ---------- reference data (public) ----------
let categoriesCache: Promise<Category[]> | null = null;
export function getCategories(): Promise<Category[]> {
  if (!categoriesCache) {
    categoriesCache = api<Category[]>("/categories").catch((e) => {
      categoriesCache = null;
      throw e;
    });
  }
  return categoriesCache;
}

export function getDepartments(): Promise<Department[]> {
  return api<Department[]>("/departments");
}

// ---------- staff ----------
export function listGrievances(params: { status?: string; limit?: number; offset?: number } = {}) {
  const q = new URLSearchParams();
  if (params.status) q.set("status", params.status);
  q.set("limit", String(params.limit ?? 50));
  q.set("offset", String(params.offset ?? 0));
  return api<StaffView[]>(`/grievances?${q.toString()}`, { auth: "staff" });
}

/** Load up to `max` tickets (pages of 100) for dashboards and filtered views. */
export async function listAllGrievances(max = 500): Promise<StaffView[]> {
  // first page, then the rest in parallel (the API checks every ticket with OPA, so pages take a moment each)
  const first = await listGrievances({ limit: 100, offset: 0 });
  if (first.length < 100 || max <= 100) return first;
  const offsets: number[] = [];
  for (let o = 100; o < max; o += 100) offsets.push(o);
  const rest = await Promise.all(offsets.map((offset) => listGrievances({ limit: 100, offset })));
  const seen = new Set<string>();
  return [first, ...rest].flat().filter((g) => (seen.has(g.grievance_id) ? false : (seen.add(g.grievance_id), true)));
}

/** Exact district numbers (supervisor only; the server says 403 to everyone else). */
export function getBottlenecks() {
  return api<Bottlenecks>("/insights/bottlenecks", { auth: "staff" });
}

export function getHotspots() {
  return api<Hotspots>("/insights/hotspots", { auth: "staff" });
}

export function getGrievance(gid: string) {
  return api<StaffView>(`/grievances/${encodeURIComponent(gid)}`, { auth: "staff" });
}

export function getTimeline(gid: string) {
  return api<TimelineRow[]>(`/grievances/${encodeURIComponent(gid)}/timeline`, { auth: "staff" });
}

export function changeStatus(gid: string, toStatus: StatusName, reason: string, expectedVersion: number,
                             idempotencyKey = newIdempotencyKey()) {
  return api<{ grievance_id: string; from: StatusName; to: StatusName; version: number }>(
    `/grievances/${encodeURIComponent(gid)}/status`,
    {
      method: "PATCH", auth: "staff", headers: { "Idempotency-Key": idempotencyKey },
      body: { to_status: toStatus, reason, expected_version: expectedVersion },
    },
  );
}

export function assignGrievance(gid: string, staffId: string, expectedVersion: number) {
  return api<{ grievance_id: string; status: StatusName; assigned_to: string; version: number }>(
    `/grievances/${encodeURIComponent(gid)}/assignment`,
    {
      method: "PATCH", auth: "staff", headers: { "Idempotency-Key": newIdempotencyKey() },
      body: { staff_id: staffId, expected_version: expectedVersion },
    },
  );
}

export function getDuplicates(gid: string) {
  return api<DuplicatesOut>(`/duplicates/${encodeURIComponent(gid)}`, { auth: "staff" });
}

export function getIncident(groupId: number) {
  return api<IncidentGroup>(`/incidents/${groupId}`, { auth: "staff" });
}

export function decideIncident(groupId: number, confirm: boolean, note?: string) {
  return api<{ group_id: number; group_status: string; decided: string[]; status: string }>(
    `/incidents/${groupId}/decision`, { method: "POST", auth: "staff", body: { confirm, note: note || null } },
  );
}

export function listAlerts(openOnly = true, grievanceId?: string) {
  const q = new URLSearchParams({ open_only: String(openOnly), limit: "200" });
  if (grievanceId) q.set("grievance_id", grievanceId);
  return api<AlertRow[]>(`/alerts?${q.toString()}`, { auth: "staff" });
}

export function ackAlert(id: number) {
  return api<AlertRow>(`/alerts/${id}/ack`, { method: "POST", auth: "staff" });
}
