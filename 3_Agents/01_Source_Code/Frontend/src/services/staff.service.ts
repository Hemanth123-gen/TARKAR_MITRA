import { api } from "@/services/api";

/** One person a complaint can be given to (GET /staff: names and roles only, no phone or e-mail). */
export interface StaffMember {
  id: string;
  display_name: string;
  role: "OFFICER" | "SENSITIVE_OFFICER";
  department_id: string | null;
}

/** Officers the signed-in staff member may pick from. The server limits officers to their own department;
 *  a supervisor may pass a department. */
export function listStaff(departmentId?: string | null): Promise<StaffMember[]> {
  const q = departmentId ? `?department_id=${encodeURIComponent(departmentId)}` : "";
  return api<StaffMember[]>(`/staff${q}`, { auth: "staff" });
}

/** Same rule as the server's assign check: a sensitive case goes only to the sensitive-case officer;
 *  a normal case only to officers of the case's own department. */
export function canTake(s: StaffMember, c: { sensitive: boolean; department_id: string | null }): boolean {
  return c.sensitive ? s.role === "SENSITIVE_OFFICER" : s.department_id === c.department_id;
}
