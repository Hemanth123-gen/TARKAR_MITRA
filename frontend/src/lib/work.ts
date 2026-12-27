import type { StaffView } from "@/types/api";

export type Deadline = "late" | "soon" | "ok";
/** Same rule as the backend SLA checker: "soon" when 75% of the allowed time is used. */
export function deadlineOf(g: Pick<StaffView, "sla_due_at">, slaDays: number, now: number): Deadline {
  if (!g.sla_due_at) return "ok";
  const left = new Date(g.sla_due_at).getTime() - now;
  if (left <= 0) return "late";
  return left <= 0.25 * Math.max(slaDays, 1) * 86400000 ? "soon" : "ok";
}
export const COLOR: Record<Deadline, { bg: string; ink: string }> = {
  late: { bg: "#d8432f", ink: "#ffffff" }, soon: { bg: "#f3b63f", ink: "#1f171c" }, ok: { bg: "#0b6e6a", ink: "#ffffff" },
};
/** Work an officer still has to do. RESOLVED waits for the citizen's answer, CLOSED is finished. */
export const isOpen = (g: StaffView) => g.status !== "CLOSED" && g.status !== "RESOLVED";
export const isNew = (g: StaffView) => g.status === "SUBMITTED" || g.status === "ROUTED" || g.status === "REOPENED";
export const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
export const worst = (d: Deadline[]): Deadline => (d.includes("late") ? "late" : d.includes("soon") ? "soon" : "ok");
