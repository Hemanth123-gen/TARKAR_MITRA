"use client";
import { useStaff } from "@/hooks/useStaff";
import type { Me } from "@/types/api";

export function useMe(): Me | null {
  const s = useStaff();
  return s.status === "ready" ? s.me : null;
}
