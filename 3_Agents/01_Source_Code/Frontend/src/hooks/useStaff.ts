"use client";
import { useEffect, useSyncExternalStore } from "react";
import { ensureStaff, staffState, subscribeStaff, type StaffState } from "@/lib/staff-store";

const SERVER: StaffState = { status: "unknown" };

export function useStaff(): StaffState {
  const s = useSyncExternalStore(subscribeStaff, staffState, () => SERVER);
  useEffect(() => {
    void ensureStaff();
  }, []);
  return s;
}
