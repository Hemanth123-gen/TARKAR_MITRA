"use client";
import QueueTable from "@/components/complaints/QueueTable";
import LoadState from "@/components/shared/LoadState";
import RoleGate from "@/components/shared/RoleGate";
import { useLoad } from "@/hooks/useLoad";
import { useNow } from "@/hooks/useNow";
import { listAllGrievances } from "@/services/complaint.service";

function SensitiveQueuePageInner() {
  const now = useNow();
  const load = useLoad(() => listAllGrievances(500));
  return (
    <RoleGate roles={["SENSITIVE_OFFICER"]}>
      {() => (
        <div className="space-y-4">
          <div>
            <h1 className="text-2xl font-bold">Sensitive queue · संवेदनशील तक्रारी</h1>
            <p className="text-sm text-muted">Only the authorised sensitive-case officer sees these. AI never closes a sensitive case.</p>
          </div>
          <LoadState {...load}>
            {(rows) => <QueueTable rows={rows.filter((g) => g.sensitive && g.status !== "CLOSED")} caption="Sensitive queue" now={now} />}
          </LoadState>
        </div>
      )}
    </RoleGate>
  );
}

// Load data only after the role check, so other roles never call an endpoint they may not use.
export default function SensitiveQueuePage() {
  return <RoleGate roles={["SENSITIVE_OFFICER"]}>{() => <SensitiveQueuePageInner />}</RoleGate>;
}
