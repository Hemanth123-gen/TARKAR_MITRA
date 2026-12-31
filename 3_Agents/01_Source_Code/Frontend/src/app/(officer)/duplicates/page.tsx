"use client";
import Link from "next/link";
import DuplicatePanel from "@/components/complaints/DuplicatePanel";
import LoadState from "@/components/shared/LoadState";
import RoleGate from "@/components/shared/RoleGate";
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { listAllGrievances } from "@/services/complaint.service";

function DuplicatesPageInner() {
  const { x } = useStaffText();
  const load = useLoad(() => listAllGrievances(500));
  return (
    <RoleGate roles={["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"]}>
      {() => (
        <div className="space-y-5">
          <div>
            <h1 className="text-2xl font-bold">{x("Possible duplicates")}</h1>
            <p className="text-sm text-muted">
              {x("The Duplicate agent suggests tickets about the same incident. You decide; tickets are never merged and each keeps its own number and status.")}
            </p>
          </div>
          <LoadState {...load}>
            {(rows) => {
              const all = rows.filter((g) => (g.duplicate_candidates?.length ?? 0) > 0 && g.status !== "CLOSED");
              const withDup = all.slice(0, 15);
              if (!withDup.length) return <p className="card text-muted">{x("No open tickets with duplicate suggestions.")}</p>;
              return (
                <div className="space-y-4">
                  <p className="text-sm text-muted">{x("Showing the {n} most urgent of {total} open tickets with suggestions (open a ticket for the rest).", { n: withDup.length, total: all.length })}</p>
                  {withDup.map((g) => (
                    <div key={g.grievance_id} className="space-y-1">
                      <p className="font-semibold">
                        <Link href={`/complaints/${g.grievance_id}`} className="font-mono text-brand-700 underline">{g.grievance_id}</Link>{" "}
                        · {g.category} · {g.taluka ?? ""} {g.locality ?? ""}
                      </p>
                      <DuplicatePanel g={g} canDecide />
                    </div>
                  ))}
                </div>
              );
            }}
          </LoadState>
        </div>
      )}
    </RoleGate>
  );
}

// Load data only after the role check, so other roles never call an endpoint they may not use.
export default function DuplicatesPage() {
  return <RoleGate roles={["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"]}>{() => <DuplicatesPageInner />}</RoleGate>;
}
