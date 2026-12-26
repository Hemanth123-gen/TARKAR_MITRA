import { ApiError } from "@/services/api";
import type { Dict } from "@/lib/i18n";

/** Friendly, citizen-language message for any error. Never shows technical details. */
export function citizenError(err: unknown, t: Dict): string {
  if (err instanceof ApiError) {
    if (err.status === 0) return t.errNetwork;
    if (err.status === 429) return t.errTooMany;
    if (err.status === 401 || err.status === 403) return t.errAuth;
    if (err.status === 404) return t.errNotFound;
    if (err.status === 409 || err.status === 410) return t.draftExpired;
    if (err.status === 422 || err.status === 400) return t.errValidation;
    return t.errServer;
  }
  return t.errServer;
}
