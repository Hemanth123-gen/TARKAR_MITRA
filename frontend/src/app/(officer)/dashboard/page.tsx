"use client";
import Link from "next/link";
import BarChart from "@/components/dashboard/BarChart";
import LoadState from "@/components/shared/LoadState";
import { useLoad } from "@/hooks/useLoad";
import { useMe } from "@/hooks/useMe";
import { useNow } from "@/hooks/useNow";
import { api } from "@/services/api";
import { listAlerts, listAllGrievances } from "@/services/complaint.service";
import { ALL_STATUSES, type AiHealth, type AlertRow } from "@/types/api";

function Stat({ label, value, tone = "default", href }: { label: string; value: number | string; tone?: "default" | "warn" | "bad"; href?: string }) {
  const cls = tone === "bad" ? "border-red-700 bg-red-50" : tone === "warn" ? "border-saffron-700 bg-saffron-50" : "border-gray-200 bg-white";
  const body = (
    <>
      <span className="block text-3xl font-bold">{value}</span>
      <span className="block text-sm font-semibold text-muted">{label}</span>
    </>
  );
  return href ? (
    <Link href={href} className={`block rounded-xl border-2 p-4 no-underline hover:shadow ${cls}`}>{body}</Link>
  ) : <div className={`rounded-xl border-2 p-4 ${cls}`}>{body}</div>;
}

export default function DashboardPage() {
  const me = useMe();
  const now = useNow();
  const canAlerts = me && ["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"].includes(me.role);
  const load = useLoad(async () => {
    const [rows, alerts, health] = await Promise.all([
      listAllGrievances(500),
      canAlerts ? listAlerts(true).catch(() => [] as AlertRow[]) : Promise.resolve([] as AlertRow[]),
      api<AiHealth>("/health/ai").catch(() => null),
    ]);
    return { rows, alerts, health };
  }, `${me?.role ?? ""}`);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Dashboard · डॅशबोर्ड</h1>
          <p className="text-sm text-muted">Counts of the tickets visible to your role (up to 500 most urgent).</p>
        </div>
        <button type="button" className="btn-secondary btn-sm" onClick={load.reload} disabled={load.loading}>
          {load.loading ? "Loading…" : "Refresh"}
        </button>
      </div>
      <LoadState {...load}>
        {({ rows, alerts, health }) => {
          const open = rows.filter((g) => g.status !== "CLOSED");
          const overdue = open.filter((g) => g.sla_due_at && new Date(g.sla_due_at).getTime() < now).length;
          const review = rows.filter((g) => g.status === "HUMAN_REVIEW").length;
          const reopened = rows.filter((g) => g.status === "REOPENED").length;
          const byStatus = ALL_STATUSES.map((s) => ({ label: s.replace(/_/g, " "), value: rows.filter((g) => g.status === s).length }));
          const byPriority = ["CRITICAL", "HIGH", "MEDIUM", "LOW"].map((p) => ({ label: p, value: open.filter((g) => g.priority === p).length }));
          const cats = new Map<string, number>();
          open.forEach((g) => cats.set(g.category ?? g.category_id, (cats.get(g.category ?? g.category_id) ?? 0) + 1));
          const byCategory = [...cats.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8)
            .map(([label, value]) => ({ label: label.length > 18 ? `${label.slice(0, 17)}…` : label, value }));
          return (
            <>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
                <Stat label="Open tickets" value={open.length} href="/complaints" />
                <Stat label="SLA overdue" value={overdue} tone={overdue ? "bad" : "default"} />
                <Stat label="Officer review" value={review} tone={review ? "warn" : "default"} href="/complaints" />
                <Stat label="Reopened (disputes)" value={reopened} tone={reopened ? "warn" : "default"} href={canAlerts ? "/disputes" : undefined} />
                <Stat label="Open SLA alerts" value={canAlerts ? (alerts.length >= 200 ? "200+" : alerts.length) : "—"} tone={alerts.length ? "bad" : "default"} href={canAlerts ? "/sla-alerts" : undefined} />
                <Stat label="AI mode" value={health?.mode ?? "?"} tone={health?.mode === "human-review-only" ? "bad" : "default"} href="/trust-centre" />
              </div>
              <div className="grid gap-4 lg:grid-cols-3">
                <BarChart title="Tickets by status" data={byStatus} />
                <BarChart title="Open tickets by priority" data={byPriority} color="#9a4a00" />
                <BarChart title="Open tickets by category (top 8)" data={byCategory} color="#1d4ed8" />
              </div>
              {me?.role === "ADMIN" && (
                <p className="text-sm text-muted">Administrators see ticket metadata only, never complaint content (policy A-ADMIN-NO-CONTENT).</p>
              )}
            </>
          );
        }}
      </LoadState>
    </div>
  );
}
