"use client";
import LoadState from "@/components/shared/LoadState";
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { getDepartments } from "@/services/complaint.service";

export default function DepartmentsPage() {
  const { x } = useStaffText();
  const load = useLoad(getDepartments);
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">{x("Departments")}</h1>
      <p className="text-sm text-muted">{x("Read-only. Department contact e-mails and webhook IDs are intentionally not exposed.")}</p>
      <LoadState {...load}>
        {(rows) => (
          <div className="table-wrap bg-white">
            <table className="data-table">
              <caption className="sr-only">{x("Departments")}</caption>
              <thead><tr><th scope="col">{x("ID")}</th><th scope="col">{x("Name")}</th><th scope="col">{x("Scope")}</th><th scope="col">{x("Jurisdiction")}</th><th scope="col">{x("Mapping")}</th></tr></thead>
              <tbody>
                {rows.map((d) => (
                  <tr key={d.department_id}>
                    <td className="font-mono">{d.department_id}</td><td className="font-semibold">{d.department_name}</td>
                    <td className="min-w-56">{d.service_scope}</td><td>{d.jurisdiction_type}</td><td className="min-w-48 text-xs">{d.jurisdiction_mapping}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </LoadState>
    </div>
  );
}
