"use client";
import Link from "next/link";
import BarChart from "@/components/dashboard/BarChart";
import DistrictBoard from "@/components/staff/DistrictBoard";
import OfficerBoard from "@/components/staff/OfficerBoard";
import LoadState from "@/components/shared/LoadState";
import { departmentNames, useDepartmentName } from "@/hooks/useDepartmentName";
import { useLoad } from "@/hooks/useLoad";
import { useMe } from "@/hooks/useMe";
import { useNow } from "@/hooks/useNow";
import { api } from "@/services/api";
import { getBottlenecks, getCategories, getHotspots, listAlerts, listAllGrievances } from "@/services/complaint.service";
import { ALL_STATUSES, type AiHealth, type AlertRow } from "@/types/api";

function Stat({ label, value, tone = "default", href }: { label: string; value: number | string; tone?: "default" | "warn" | "bad"; href?: string }) {
  const cls = tone === "bad" ? "border-red-700 bg-red-50" : tone === "warn" ? "border-saffron-700 bg-saffron-50" : "border-white bg-white";
  const body = (
    <>
      <span className="block text-3xl font-bold">{value}</span>
      <span className="block text-sm font-semibold text-muted">{label}</span>
    </>
  );
  return href ? (
    <Link href={href} className={`block rounded-3xl border-2 p-4 no-underline hover:shadow ${cls}`}>{body}</Link>
  ) : <div className={`rounded-3xl border-2 p-4 ${cls}`}>{body}</div>;
}

export default function DashboardPage() {
  const me = useMe();
  const now = useNow();
  const dept = useDepartmentName(me?.department_id);
  const district = me?.role === "ADMIN" || me?.role === "SUPERVISOR";
  const canAlerts = me && ["OFFICER", "SENSITIVE_OFFICER", "SUPERVISOR"].includes(me.role);
  // on its own: this check takes seconds when the AI computer is off, and the complaints must not wait for it
  const { data: health } = useLoad(() => api<AiHealth>("/health/ai").catch(() => null), "ai");
  const load = useLoad(async () => {
    const [rows, alerts, cats, spots, names, insight] = await Promise.all([
      listAllGrievances(500),
      canAlerts ? listAlerts(true).catch(() => [] as AlertRow[]) : Promise.resolve([] as AlertRow[]),
      getCategories(),
      district ? getHotspots().catch(() => null) : Promise.resolve(null),
      district ? departmentNames().catch(() => new Map<string, string>()) : Promise.resolve(new Map<string, string>()),
      // exact counts for the whole district (the ticket list above stops at the 500 most urgent)
      me?.role === "SUPERVISOR" ? getBottlenecks().catch(() => null) : Promise.resolve(null),
    ]);
    return { rows, alerts, spots, names, insight, slaDays: new Map(cats.map((c) => [c.category_id, c.sla_days])) };
  }, `${me?.role ?? ""}`);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="font-semibold text-brand-700">{district ? "Admin view" : me?.role === "SENSITIVE_OFFICER" ? "Sensitive complaints" : "Your department"}</p>
          <h1 className="text-3xl font-semibold text-brand-800 sm:text-4xl">{district ? "Whole district, all departments" : dept || "My complaints"}</h1>
          <p>{district ? "See which taluka and which department needs help." : "You see only the complaints your account is allowed to open."}</p>
        </div>
        <button type="button" className="btn-secondary btn-sm" onClick={load.reload} disabled={load.loading}>
          {load.loading ? "Loading…" : "Refresh"}
        </button>
      </div>
      <LoadState {...load}>
        {({ rows, alerts, spots, names, insight, slaDays }) => {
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
              {district && me ? <DistrictBoard me={me} rows={rows} spots={spots} insight={insight} names={names} slaDays={slaDays} now={now} />
                : <OfficerBoard rows={rows} slaDays={slaDays} now={now} />}
              <h2 className="pt-4 text-2xl font-semibold text-brand-800">More numbers</h2>
              <p className="text-sm">Counts of the tickets visible to your role (up to 500 most urgent).</p>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
                <Stat label="Open tickets" value={open.length} href="/complaints" />
                <Stat label="SLA overdue" value={overdue} tone={overdue ? "bad" : "default"} />
                <Stat label="Officer review" value={review} tone={review ? "warn" : "default"} href="/complaints" />
                <Stat label="Reopened (disputes)" value={reopened} tone={reopened ? "warn" : "default"} href={canAlerts ? "/disputes" : undefined} />
                <Stat label="Open SLA alerts" value={canAlerts ? (alerts.length >= 200 ? "200+" : alerts.length) : "—"} tone={alerts.length ? "bad" : "default"} href={canAlerts ? "/sla-alerts" : undefined} />
                <Stat label="AI mode" value={health?.mode ?? "…"} tone={health?.mode === "human-review-only" ? "bad" : "default"} href="/trust-centre" />
              </div>
              <div className="grid gap-4 lg:grid-cols-3">
                <BarChart title="Tickets by status" data={byStatus} />
                <BarChart title="Open tickets by priority" data={byPriority} color="#a11d57" />
                <BarChart title="Open tickets by category (top 8)" data={byCategory} color="#c98a12" />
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
