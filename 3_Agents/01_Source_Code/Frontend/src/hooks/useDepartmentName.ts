"use client";
import { useEffect, useState } from "react";
import { getDepartments } from "@/services/complaint.service";

let names: Promise<Map<string, string>> | null = null;
export function departmentNames(): Promise<Map<string, string>> {
  names ??= getDepartments().then((d) => new Map(d.map((x) => [x.department_id, x.department_name])))
    .catch((e) => { names = null; throw e; });
  return names;
}

/** "Water Supply Department" for "D002". Shows the ID until the name has loaded. */
export function useDepartmentName(id: string | null | undefined): string {
  const [found, setFound] = useState<{ id: string; name: string } | null>(null);
  useEffect(() => {
    if (!id) return;
    let live = true;
    departmentNames().then((m) => { if (live) setFound({ id, name: m.get(id) ?? id }); }).catch(() => undefined);
    return () => { live = false; };
  }, [id]);
  return found && found.id === id ? found.name : id ?? "";
}
