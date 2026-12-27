"use client";
import Link from "next/link";
import { Fragment, useState } from "react";
import PriorityBadge from "@/components/officer/PriorityBadge";
import StatusBadge from "@/components/shared/StatusBadge";
import Tile, { type Tone } from "@/components/staff/Tile";
import { deadlineOf, isNew, isOpen, type Deadline } from "@/lib/work";
import type { StaffView } from "@/types/api";
import { slaText } from "@/utils/format";

type Filter = "open" | "late" | "soon" | "new" | "sensitive";
const TEXT: Record<Deadline, string> = { late: "font-semibold text-red-700", soon: "font-semibold text-saffron-700", ok: "" };

/** The officer's own work. The API already limits the rows to the officer's department (OPA policy). */
export default function OfficerBoard({ rows, slaDays, now }: { rows: StaffView[]; slaDays: Map<string, number>; now: number }) {
  const [filter, setFilter] = useState<Filter>("open");
  const [picked, setPicked] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const state = (g: StaffView) => deadlineOf(g, slaDays.get(g.category_id) ?? 1, now);
  const open = rows.filter(isOpen);
  const test: Record<Filter, (g: StaffView) => boolean> = {
    open: () => true, late: (g) => state(g) === "late", soon: (g) => state(g) === "soon", new: isNew, sensitive: (g) => g.sensitive,
  };
  const tiles: [Filter, string, Tone][] = [["open", "open for you", "white"], ["late", "late", "red"], ["soon", "due soon", "yellow"], ["new", "new, not started", "brand"]];
  if (open.some((g) => g.sensitive)) tiles.push(["sensitive", "sensitive", "wine"]);
  const list = open.filter(test[filter]);
  const shown = all ? list : list.slice(0, 10);
  const g = list.find((x) => x.grievance_id === picked) ?? list[0];
  const place = (x: StaffView) => [x.locality, x.taluka].filter(Boolean).join(", ");
  const detail = g && (
    <>
      <div><p className="text-sm text-muted">{g.grievance_id}</p>
        <h2 className="text-2xl font-semibold leading-tight">{g.subcategory ?? g.category ?? g.category_id}</h2>{place(g) && <p>{place(g)}</p>}</div>
      {g.summary && <p>{g.summary} <span className="block text-sm text-muted">AI-generated, please check</span></p>}
      <p className={`rounded-xl p-3 ${state(g) === "late" ? "bg-red-50" : state(g) === "soon" ? "bg-saffron-50" : "bg-gray-100"} ${TEXT[state(g)]}`}>
        Time limit: {slaText(g.sla_due_at, now).text}</p>
      {g.sensitive && <p className="rounded-xl bg-[#f8e0e9] p-3 font-semibold text-[#8d1746]">Only a person decides here. AI cannot reject or close this case.</p>}
      {typeof g.priority_score === "number" && <p className="flex justify-between font-semibold"><span>Priority score</span><span>{g.priority_score}</span></p>}
      <Link href={`/complaints/${g.grievance_id}`} className="btn-primary w-full">Open and work on it</Link>
    </>
  );
  return (
    <>
      <div className="grid grid-cols-2 gap-3 lg:grid-flow-col lg:auto-cols-fr lg:grid-cols-none">
        {tiles.map(([k, label, tone]) => (
          <Tile key={k} value={open.filter(test[k]).length} label={label} tone={tone} on={filter === k}
                onClick={() => { setFilter(k); setPicked(null); setAll(false); }} />
        ))}
      </div>
      {!g ? <p className="card">Nothing here now.</p> : (
        <div className="grid items-start gap-4 lg:grid-cols-[2fr_1fr]">
          <div className="table-wrap bg-white p-2">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">Your complaints, the most urgent first</caption>
              <thead className="text-muted"><tr>
                <th scope="col" className="p-3">Complaint</th><th scope="col" className="hidden p-3 sm:table-cell">Place</th>
                <th scope="col" className="p-3">Time</th><th scope="col" className="hidden p-3 sm:table-cell">Priority</th><th scope="col" className="p-3">Status</th>
              </tr></thead>
              <tbody>
                {shown.map((x) => (
                  <Fragment key={x.grievance_id}>
                  <tr className={x === g ? "bg-saffron-100" : "border-t border-gray-200"}>
                    <th scope="row" className="p-3">
                      <button type="button" className="min-h-11 cursor-pointer text-left text-base font-semibold" aria-pressed={x === g} onClick={() => setPicked(x.grievance_id)}>
                        {x.subcategory ?? x.category ?? x.category_id}<span className="block text-sm font-normal text-muted">{x.grievance_id}</span>
                      </button>
                    </th>
                    <td className="hidden p-3 sm:table-cell">{place(x) || "Hidden"}</td>
                    <td className={`p-3 ${TEXT[state(x)]}`}>{slaText(x.sla_due_at, now).text}</td>
                    <td className="hidden p-3 sm:table-cell"><PriorityBadge priority={x.priority} /></td>
                    <td className="p-3"><StatusBadge status={x.status} staff /></td>
                  </tr>
                  {x === g && <tr className="lg:hidden"><td colSpan={5} className="space-y-4 p-4 text-base">{detail}</td></tr>}
                  </Fragment>
                ))}
              </tbody>
            </table>
            {shown.length < list.length && <button type="button" className="btn mt-2 w-full bg-brand-50" onClick={() => setAll(true)}>Show all {list.length}</button>}
          </div>
          <aside className="card hidden space-y-4 lg:block" aria-live="polite" aria-label="Chosen complaint">
            {detail}
          </aside>
        </div>
      )}
    </>
  );
}
