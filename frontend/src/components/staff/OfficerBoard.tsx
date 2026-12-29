"use client";
import Link from "next/link";
import { useState } from "react";
import PriorityBadge from "@/components/officer/PriorityBadge";
import StatusBadge from "@/components/shared/StatusBadge";
import Icon from "@/components/site/Icon";
import Tile, { type Tone } from "@/components/staff/Tile";
import { useStaffText } from "@/lib/staff-text";
import { deadlineOf, isNew, isOpen, type Deadline } from "@/lib/work";
import type { StaffView } from "@/types/api";
import { formatDate, slaText } from "@/utils/format";

type Filter = "open" | "late" | "soon" | "new" | "sensitive";
const EDGE: Record<Deadline, string> = { late: "#c0392b", soon: "#b7791f", ok: "var(--color-brand-600)" };
const CHIP: Record<Deadline, string> = { late: "bg-red-50 text-red-800", soon: "bg-saffron-50 text-saffron-800", ok: "bg-gray-100 text-gray-800" };

/** The officer's own work, kept simple: four counts (they also filter) and one list of complaint cards, the most
 *  urgent first. One press opens a complaint. The API already limits the rows to the officer's department (OPA). */
export default function OfficerBoard({ rows, slaDays, now }: { rows: StaffView[]; slaDays: Map<string, number>; now: number }) {
  const { x: tr, lang } = useStaffText();
  const [filter, setFilter] = useState<Filter>("open");
  const [all, setAll] = useState(false);
  const [order, setOrder] = useState<"urgent" | "newest">("urgent");
  const state = (g: StaffView) => deadlineOf(g, slaDays.get(g.category_id) ?? 1, now);
  const open = rows.filter(isOpen);
  const test: Record<Filter, (g: StaffView) => boolean> = {
    open: () => true, late: (g) => state(g) === "late", soon: (g) => state(g) === "soon", new: isNew, sensitive: (g) => g.sensitive,
  };
  const tiles: [Filter, string, Tone][] = [["open", "open for you", "white"], ["late", "late", "red"], ["soon", "due soon", "yellow"], ["new", "new, not started", "brand"]];
  if (open.some((g) => g.sensitive)) tiles.push(["sensitive", "sensitive", "wine"]);
  const filtered = open.filter(test[filter]);
  const list = order === "newest"  // newest first: a complaint just filed is at the top, with its date and time
    ? [...filtered].sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? ""))
    : filtered;
  const shown = all ? list : list.slice(0, 12);
  const place = (x: StaffView) => [x.locality, x.taluka].filter(Boolean).join(", ");

  return (
    <>
      <div className="grid grid-cols-2 gap-3 lg:grid-flow-col lg:auto-cols-fr lg:grid-cols-none">
        {tiles.map(([k, label, tone]) => (
          <Tile key={k} value={open.filter(test[k]).length} label={tr(label)} tone={tone} on={filter === k}
                onClick={() => { setFilter(k); setAll(false); }} />
        ))}
      </div>

      <section className="work" aria-labelledby="work-t">
        <div className="work-head">
          <h2 id="work-t">{tr("Your work")} <span>{list.length}</span></h2>
          <div className="work-order" role="group" aria-label={tr("Order")}>
            {(["urgent", "newest"] as const).map((o) => (
              <button key={o} type="button" aria-pressed={order === o} onClick={() => setOrder(o)}>
                {tr(o === "urgent" ? "Most urgent first" : "Newest first")}
              </button>
            ))}
          </div>
        </div>

        {list.length === 0 ? (
          <div className="work-empty"><Icon name="ok" /><p>{tr("Nothing here now.")}</p></div>
        ) : (
          <ul className="work-list">
            {shown.map((x) => {
              const d = state(x);
              return (
                <li key={x.grievance_id}>
                  <Link href={`/complaints/${x.grievance_id}`} className="work-card" style={{ borderLeftColor: EDGE[d] }}>
                    <span className="work-main">
                      <b>{x.subcategory ?? x.category ?? x.category_id}</b>
                      {x.summary && <span className="work-sum">{x.summary}</span>}
                      <span className="work-meta">
                        <span>{x.grievance_id}</span>
                        <span>{place(x) || tr("Hidden")}</span>
                        <span>{tr("Filed")} {formatDate(x.created_at, lang)}</span>
                        {x.sensitive && <span className="font-semibold text-[#8d1746]">{tr("sensitive")}</span>}
                      </span>
                    </span>
                    <span className="work-side">
                      <span className={`work-chip ${CHIP[d]}`}><Icon name="clock" />{slaText(x.sla_due_at, now, lang).text}</span>
                      <span className="flex flex-wrap justify-end gap-1"><PriorityBadge priority={x.priority} /><StatusBadge status={x.status} staff /></span>
                      <span className="work-open">{tr("Open it")} <Icon name="chev" /></span>
                    </span>
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
        {shown.length < list.length && (
          <button type="button" className="work-more" onClick={() => setAll(true)}>{tr("Show all {n}", { n: list.length })}</button>
        )}
      </section>
    </>
  );
}
