"use client";
import { useSyncExternalStore } from "react";
import { getToken, sessionVersion, subscribe, type TokenKind } from "@/lib/session";

/** Re-render when a token is set or cleared; returns whether a token of this kind is present. */
export function useHasToken(kind: TokenKind): boolean {
  useSyncExternalStore(subscribe, sessionVersion, () => 0);
  return typeof window !== "undefined" && getToken(kind) !== null;
}
