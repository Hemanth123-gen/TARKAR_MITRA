"use client";
import { useSyncExternalStore } from "react";

const noop = () => () => {};

/** Links to the public status page and Langfuse, derived from the current host (status.<site>, langfuse.<site>). */
export function useSiteLinks(): { status: string | null; langfuse: string | null } {
  const host = useSyncExternalStore(noop, () => window.location.hostname, () => null);
  if (!host) return { status: null, langfuse: null };
  return { status: `https://status.${host}/`, langfuse: `https://langfuse.${host}/` };
}
