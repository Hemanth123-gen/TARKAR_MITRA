"use client";
import BarChart from "@/components/dashboard/BarChart";
import DistrictBoard from "@/components/staff/DistrictBoard";
import OfficerBoard from "@/components/staff/OfficerBoard";
import LoadState from "@/components/shared/LoadState";
import { departmentNames, useDepartmentName } from "@/hooks/useDepartmentName";
import { useLoad } from "@/hooks/useLoad";
import { useMe } from "@/hooks/useMe";
import { useNow } from "@/hooks/useNow";
import { useStaffText } from "@/lib/staff-text";
import { getBottlenecks, getCategories, getHotspots, listAllGrievances } from "@/services/complaint.service";
import { ALL_STATUSES } from "@/types/api";

const LOCALE = { en: "en-IN", mr: "mr-IN", hi: "hi-IN" } as const;

export default function DashboardPage() {
  const me = useMe();
  const now = useNow();
  const { x, lang } = useStaffText();
  const dept = useDepartmentName(me?.department_id);
  const district = me?.role === "ADMIN" || me?.role === "SUPERVISOR";
  const load = useLoad(async () => {
    const [rows, cats, spots, names, insight] = await Promise.all([
      listAllGrievances(500),
      getCategories(),
      district ? getHotspots().catch(() => null) : Promise.resolve(null),
      district ? departmentNames().catch(() => new Map<string, string>()) : Promise.resolve(new Map<string, string>()),
      // exact counts for the whole district (the ticket list above stops at the 500 most urgent)
      me?.role === "SUPERVISOR" ? getBottlenecks().catch(() => null) : Promise.resolve(null),
    ]);
    return { rows, spots, names, insight, slaDays: new Map(cats.map((c) => [c.category_id, c.sla_days])) };
  }, `${me?.role ?? ""}`);
  const today = new Date(now).toLocaleDateString(LOCALE[lang], { weekday: "long", day: "numeric", month: "long", year: "numeric" });

  return (
    <div className="space-y-5">
      <section className="dash-hero">
        <div className="dash-hero-in">
          <p className="dash-kicker">{district ? x("Admin view") : me?.role === "SENSITIVE_OFFICER" ? x("Sensitive complaints") : x("Your department")}</p>
          <h1>{district ? x("Whole district, all departments") : dept || x("My complaints")}</h1>
          <p>{district ? x("See which taluka and which department needs help.") : x("You see only the complaints your account is allowed to open.")}</p>
          <p className="dash-date">{today}</p>
        </div>
        <button type="button" className="dash-refresh" onClick={load.reload} disabled={load.loading}>
          {load.loading ? x("Loading…") : x("Refresh")}
        </button>
      </section>
      <LoadState {...load}>
        {({ rows, spots, names, insight, slaDays }) => {
          const open = rows.filter((g) => g.status !== "CLOSED");
          const byStatus = ALL_STATUSES.map((s) => ({ label: x(s.replace(/_/g, " ")), value: rows.filter((g) => g.status === s).length }));
          const byPriority = ["CRITICAL", "HIGH", "MEDIUM", "LOW"].map((p) => ({ label: x(p), value: open.filter((g) => g.priority === p).length }));
          const cats = new Map<string, number>();
          // district view: sensitive complaints are never counted per category (a small number could point to a person)
          open.filter((g) => !(district && g.sensitive)).forEach((g) => cats.set(g.category ?? g.category_id, (cats.get(g.category ?? g.category_id) ?? 0) + 1));
          const byCategory = [...cats.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8)
            .map(([label, value]) => ({ label: label.length > 16 ? `${label.slice(0, 15)}…` : label, value }));
          return (
            <>
              {district && me ? <DistrictBoard me={me} rows={rows} spots={spots} insight={insight} names={names} slaDays={slaDays} now={now} />
                : <OfficerBoard rows={rows} slaDays={slaDays} now={now} />}
              {district && rows.length > 0 && ( // charts: admin / supervisor only; the officer desk stays simple
                <div className="grid gap-4 pt-2 lg:grid-cols-3">
                  <BarChart title={x("Tickets by status")} data={byStatus} />
                  <BarChart title={x("Open tickets by priority")} data={byPriority} color="#a11d57" />
                  <BarChart title={x("Open tickets by category (top 8)")} data={byCategory} color="#c98a12" />
                </div>
              )}
            </>
          );
        }}
      </LoadState>
    </div>
  );
}
