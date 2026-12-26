"use client";
import LoadState from "@/components/shared/LoadState";
import { useLoad } from "@/hooks/useLoad";
import { getDepartments } from "@/services/complaint.service";

export default function DepartmentsPage() {
  const load = useLoad(getDepartments);
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Departments · विभाग</h1>
      <p className="text-sm text-muted">Read-only. Department contact e-mails and webhook IDs are intentionally not exposed.</p>
      <LoadState {...load}>
        {(rows) => (
          <div className="table-wrap bg-white">
            <table className="data-table">
              <caption className="sr-only">Departments</caption>
              <thead><tr><th scope="col">ID</th><th scope="col">Name</th><th scope="col">Scope</th><th scope="col">Jurisdiction</th><th scope="col">Mapping</th></tr></thead>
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
