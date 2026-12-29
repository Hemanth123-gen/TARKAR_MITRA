"use client";
import { useMemo, useState } from "react";
import LoadState from "@/components/shared/LoadState";
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { getCategories } from "@/services/complaint.service";

export default function CategoriesPage() {
  const { x } = useStaffText();
  const load = useLoad(getCategories);
  const [q, setQ] = useState("");
  const rows = useMemo(() => {
    const s = q.toLowerCase().trim();
    return (load.data ?? []).filter((c) => !s || `${c.category_id} ${c.category} ${c.subcategory} ${c.responsible_department}`.toLowerCase().includes(s));
  }, [load.data, q]);
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">{x("Category master")}</h1>
      <p className="text-sm text-muted">{x("Read-only. The official list the AI must choose from; changes go through the data team and OPA data.")}</p>
      <div className="max-w-md">
        <label htmlFor="cq" className="field-label text-sm">{x("Search")}</label>
        <input id="cq" className="field" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <LoadState {...load}>
        {() => (
          <div className="table-wrap bg-white">
            <table className="data-table">
              <caption className="sr-only">{x("Categories")}</caption>
              <thead><tr>
                <th scope="col">{x("ID")}</th><th scope="col">{x("Category")}</th><th scope="col">{x("Subcategory")}</th><th scope="col">{x("Department")}</th>
                <th scope="col">{x("SLA")}</th><th scope="col">{x("Priority")}</th><th scope="col">{x("Sensitive")}</th><th scope="col">{x("Hide identity")}</th>
                <th scope="col">{x("Auto-route")}</th><th scope="col">{x("Policy note")}</th>
              </tr></thead>
              <tbody>
                {rows.map((c) => (
                  <tr key={c.category_id}>
                    <td className="font-mono">{c.category_id}</td><td>{c.category}</td><td>{c.subcategory}</td>
                    <td>{c.responsible_department} <span className="text-xs text-muted">({c.responsible_department_id})</span></td>
                    <td>{x("{n} d", { n: c.sla_days })}</td><td>{c.default_priority}</td>
                    <td>{c.sensitive ? x("Yes") : x("No")}</td><td>{c.identity_hiding ? x("Yes") : x("No")}</td>
                    <td>{c.auto_resolution_allowed ? x("Allowed") : x("Officer review")}</td>
                    <td className="min-w-56 text-xs">{c.policy_note}</td>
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
