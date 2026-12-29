"use client";
import QueueTable from "@/components/complaints/QueueTable";
import LoadState from "@/components/shared/LoadState";
import RoleGate from "@/components/shared/RoleGate";
import { useLoad } from "@/hooks/useLoad";
import { useMe } from "@/hooks/useMe";
import { useNow } from "@/hooks/useNow";
import { useStaffText } from "@/lib/staff-text";
import { listAllGrievances } from "@/services/complaint.service";

const WAITING = new Set(["ROUTED", "HUMAN_REVIEW", "REOPENED"]);

function AssignmentsPageInner() {
  const me = useMe();
  const now = useNow();
  const { x } = useStaffText();
  const load = useLoad(() => listAllGrievances(500));
  return (
    <RoleGate roles={["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"]}>
      {() => (
        <div className="space-y-5">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h1 className="text-2xl font-bold">{x("Assignments")}</h1>
              <p className="text-sm text-muted">{x("Open a ticket to assign it (“Assign to me” or by staff ID). Every assignment is checked by policy.")}</p>
            </div>
            <button type="button" className="btn-secondary btn-sm" onClick={load.reload} disabled={load.loading}>{x("Refresh")}</button>
          </div>
          <LoadState {...load}>
            {(rows) => {
              const mine = rows.filter((g) => g.assigned_to && g.assigned_to === me?.id && g.status !== "CLOSED");
              const waiting = rows.filter((g) => !g.assigned_to && WAITING.has(g.status));
              const assigned = rows.filter((g) => g.assigned_to && g.assigned_to !== me?.id && g.status !== "CLOSED");
              return (
                <>
                  <section className="space-y-2">
                    <h2 className="text-lg font-bold">{x("Assigned to me ({n})", { n: mine.length })}</h2>
                    <QueueTable rows={mine} caption={x("Assigned to me")} now={now} />
                  </section>
                  <section className="space-y-2">
                    <h2 className="text-lg font-bold">{x("Waiting for assignment ({n})", { n: waiting.length })}</h2>
                    <QueueTable rows={waiting} caption={x("Waiting for assignment")} now={now} />
                  </section>
                  <section className="space-y-2">
                    <h2 className="text-lg font-bold">{x("Assigned to other officers ({n})", { n: assigned.length })}</h2>
                    <QueueTable rows={assigned} caption={x("Assigned to others")} now={now} />
                  </section>
                </>
              );
            }}
          </LoadState>
        </div>
      )}
    </RoleGate>
  );
}

// Load data only after the role check, so other roles never call an endpoint they may not use.
export default function AssignmentsPage() {
  return <RoleGate roles={["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"]}>{() => <AssignmentsPageInner />}</RoleGate>;
}
