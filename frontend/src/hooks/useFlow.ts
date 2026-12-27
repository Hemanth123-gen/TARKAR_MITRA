"use client";
import { useSyncExternalStore } from "react";
import { getCreated, getDraft, getVoiceExtras } from "@/lib/flow-store";

const noop = () => () => {};

/** Read the in-memory draft / result without hydration mismatches (server snapshot = null). */
export function useFlowDraft() {
  return useSyncExternalStore(noop, getDraft, () => null);
}

export function useFlowCreated() {
  return useSyncExternalStore(noop, getCreated, () => null);
}

export function useVoiceExtras() {
  return useSyncExternalStore(noop, getVoiceExtras, () => null);
}
