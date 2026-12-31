"use client";
import QueueTable from "@/components/complaints/QueueTable";
import LoadState from "@/components/shared/LoadState";
import RoleGate from "@/components/shared/RoleGate";
import { useLoad } from "@/hooks/useLoad";
import { useNow } from "@/hooks/useNow";
import { useStaffText } from "@/lib/staff-text";
import { listGrievances } from "@/services/complaint.service";

function DisputesPageInner() {
  const now = useNow();
  const { x } = useStaffText();
  const load = useLoad(() => listGrievances({ status: "REOPENED", limit: 100 }));
  return (
    <RoleGate roles={["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"]}>
      {() => (
        <div className="space-y-4">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h1 className="text-2xl font-bold">{x("Disputes")}</h1>
              <p className="text-sm text-muted">{x("Tickets the citizen said are not fixed, or disputed. They are reopened and escalated automatically.")}</p>
            </div>
            <button type="button" className="btn-secondary btn-sm" onClick={load.reload} disabled={load.loading}>{x("Refresh")}</button>
          </div>
          <LoadState {...load}>
            {(rows) => <QueueTable rows={rows} caption={x("Disputed (reopened) tickets")} now={now} />}
          </LoadState>
        </div>
      )}
    </RoleGate>
  );
}

// Load data only after the role check, so other roles never call an endpoint they may not use.
export default function DisputesPage() {
  return <RoleGate roles={["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"]}>{() => <DisputesPageInner />}</RoleGate>;
}
