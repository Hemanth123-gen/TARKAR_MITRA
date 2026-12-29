"use client";
// Extension 03: tasks given to my department from any complaint (officer), or stopped hand-off loops and tasks I hold
// (supervisor / senior officer).
import { TaskCard, type Task } from "@/components/complaints/TasksPanel";
import LoadState from "@/components/shared/LoadState";
import RoleGate from "@/components/shared/RoleGate";
import { useLoad } from "@/hooks/useLoad";
import { useStaffText } from "@/lib/staff-text";
import { api } from "@/services/api";
import { getDepartments } from "@/services/complaint.service";

function TasksInner({ lead }: { lead: boolean }) {
  const { x } = useStaffText();
  const load = useLoad(() => api<Task[]>("/tasks/mine", { auth: "staff" }), "mine");
  const deps = useLoad(() => getDepartments(), "departments");
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">{x("Linked tasks")}</h1>
          <p className="text-sm text-muted">{x(lead ? "Hand-off loops that were stopped (assign each one) and tasks you hold." : "Tasks your department must do for complaints of any department. Start only what can start now.")}</p>
        </div>
        <button type="button" className="btn-secondary btn-sm" onClick={load.reload} disabled={load.loading}>{x("Refresh")}</button>
      </div>
      <LoadState {...load}>
        {(rows) => rows.length === 0 ? <p className="card text-muted">{x("No open tasks.")}</p> : (
          <ul className="space-y-2">
            {rows.map((t) => <TaskCard key={t.id} task={t} departments={deps.data ?? []} lead={lead} showCase onChanged={() => load.reload()} />)}
          </ul>
        )}
      </LoadState>
    </div>
  );
}

export default function TasksPage() {
  return <RoleGate roles={["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"]}>{(me) => <TasksInner lead={me.role === "SUPERVISOR"} />}</RoleGate>;
}
