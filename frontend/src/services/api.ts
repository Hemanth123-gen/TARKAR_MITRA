/**
 * Small fetch wrapper for the Takrar Mitra API (same origin, /api/v1).
 *
 * Tokens: the API returns the ACCESS token in the JSON body and puts the REFRESH token in an httpOnly,
 * Secure, SameSite=Strict cookie scoped to /api/v1/auth. We keep access tokens in memory only (never in
 * localStorage/sessionStorage); after a reload, staff pages call /auth/refresh to get a new one.
 */
import { getToken, setToken, type TokenKind } from "@/lib/session";

export const API_BASE = "/api/v1";
/** Sent on window when the server refused the refresh cookie (login over, e.g. the 7-day limit): lib/staff-store signs out. */
export const STAFF_SESSION_ENDED = "tm:staff-session-ended";
/** Sent when the citizen's 30-day login is over (refresh refused): lib/citizen-store signs them out. */
export const CITIZEN_SESSION_ENDED = "tm:citizen-session-ended";

let citizenRefreshing: Promise<boolean> | null = null;

/** New 30-minute citizen token from the httpOnly 'stay logged in' cookie. Single-flight like the staff one. */
export function refreshCitizenToken(): Promise<boolean> {
  if (!citizenRefreshing) {
    citizenRefreshing = (async () => {
      try {
        const res = await fetch(`${API_BASE}/auth/citizen/refresh`, {
          method: "POST", credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store",
        });
        if (!res.ok) {
          setToken("citizen", null);
          if (res.status === 401) window.dispatchEvent(new Event(CITIZEN_SESSION_ENDED));
          return false;
        }
        const data = (await res.json()) as { access_token: string; expires_in: number };
        setToken("citizen", data.access_token, data.expires_in);
        return true;
      } catch {
        return false;
      } finally {
        setTimeout(() => { citizenRefreshing = null; }, 0);
      }
    })();
  }
  return citizenRefreshing;
}

export class ApiError extends Error {
  status: number; // 0 = network error / timeout
  detail: unknown;
  constructor(status: number, detail: unknown, message?: string) {
    super(message ?? (typeof detail === "string" ? detail : `HTTP ${status}`));
    this.status = status;
    this.detail = detail;
  }
}

type AuthMode = TokenKind | "none";

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  auth?: AuthMode;
  headers?: Record<string, string>;
  timeoutMs?: number;
  signal?: AbortSignal;
}

let refreshing: Promise<boolean> | null = null;

/** Get a new staff access token from the refresh cookie. Single-flight: parallel 401s share one call. */
export function refreshStaffToken(): Promise<boolean> {
  if (!refreshing) {
    refreshing = (async () => {
      try {
        const res = await fetch(`${API_BASE}/auth/refresh`, {
          method: "POST",
          credentials: "same-origin",
          headers: { Accept: "application/json" },
          cache: "no-store",
        });
        if (!res.ok) {
          setToken("staff", null);
          if (res.status === 401) window.dispatchEvent(new Event(STAFF_SESSION_ENDED));
          return false;
        }
        const data = (await res.json()) as { access_token: string; expires_in: number };
        setToken("staff", data.access_token, data.expires_in);
        return true;
      } catch {
        return false;
      } finally {
        setTimeout(() => {
          refreshing = null;
        }, 0);
      }
    })();
  }
  return refreshing;
}

async function rawRequest(path: string, opts: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json", ...(opts.headers ?? {}) };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  const auth = opts.auth ?? "none";
  if (auth !== "none") {
    const token = getToken(auth);
    if (token) headers["Authorization"] = `Bearer ${token}`;
  }
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), opts.timeoutMs ?? 30000);
  const onAbort = () => controller.abort();
  opts.signal?.addEventListener("abort", onAbort);
  try {
    return await fetch(`${API_BASE}${path}`, {
      method: opts.method ?? "GET",
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      credentials: "same-origin",
      cache: "no-store",
      signal: controller.signal,
    });
  } catch (err) {
    if (opts.signal?.aborted) throw err;
    throw new ApiError(0, "network", "Network error");
  } finally {
    clearTimeout(timeout);
    opts.signal?.removeEventListener("abort", onAbort);
  }
}

export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  let res = await rawRequest(path, opts);
  if (res.status === 401 && opts.auth === "staff") {
    if (await refreshStaffToken()) res = await rawRequest(path, opts);
  }
  if (res.status === 401 && opts.auth === "citizen") {
    if (await refreshCitizenToken()) res = await rawRequest(path, opts); // 30-minute token ran out: renew quietly
    else setToken("citizen", null);
  }
  if (res.status === 204) return undefined as T;
  let data: unknown = null;
  const type = res.headers.get("content-type") ?? "";
  if (type.includes("application/json")) {
    try {
      data = await res.json();
    } catch {
      data = null;
    }
  }
  if (!res.ok) {
    const detail = data && typeof data === "object" && "detail" in data ? (data as { detail: unknown }).detail : data;
    throw new ApiError(res.status, detail);
  }
  return data as T;
}

/** Human-readable English detail for staff screens (never a stack trace). */
export function errorDetail(err: unknown): string {
  if (!(err instanceof ApiError)) return "Something went wrong. Please try again.";
  if (err.status === 0) return "No connection to the server. Check the network and try again.";
  if (err.status === 429) return "Too many tries. Please wait a few minutes.";
  const d = err.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) {
    return d
      .map((x) => (x && typeof x === "object" && "msg" in x ? String((x as { msg: unknown }).msg) : ""))
      .filter(Boolean)
      .join("; ") || "Some details are not valid.";
  }
  if (d && typeof d === "object") {
    const o = d as { message?: unknown; rules?: unknown };
    const rules = Array.isArray(o.rules) && o.rules.length ? ` (${o.rules.join(", ")})` : "";
    if (typeof o.message === "string") return o.message + rules;
  }
  if (err.status >= 500) return "Server error. Please try again in a minute.";
  return `Request failed (${err.status}).`;
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}
