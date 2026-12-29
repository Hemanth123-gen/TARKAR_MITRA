"use client";
import { useEffect, useSyncExternalStore } from "react";
import { citizenState, ensureCitizen, subscribeCitizen, type CitizenState } from "@/lib/citizen-store";

const SERVER: CitizenState = { status: "unknown" };

/** The logged-in citizen (restored from the 30-day cookie on first use). */
export function useCitizen(): CitizenState {
  const s = useSyncExternalStore(subscribeCitizen, citizenState, () => SERVER);
  useEffect(() => {
    void ensureCitizen();
  }, []);
  return s;
}
