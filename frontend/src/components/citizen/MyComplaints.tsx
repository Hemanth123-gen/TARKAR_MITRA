"use client";
import { useState } from "react";
import ComplaintCard, { type CardData } from "@/components/citizen/ComplaintCard";
import CitizenAuthForm from "@/components/citizen/CitizenAuthForm";
import TrackingView from "@/components/citizen/TrackingView";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import Icon from "@/components/site/Icon";
import { useLoad } from "@/hooks/useLoad";
import { useCitizen } from "@/hooks/useCitizen";
import { citizenError } from "@/lib/errors";
import { STATUS_LABELS } from "@/lib/i18n";
import { serviceName, useSite } from "@/lib/site-text";
import { myGrievances, sendFeedback } from "@/services/complaint.service";
import type { PublicView, StatusName } from "@/types/api";
import { formatDate } from "@/utils/format";

const STEP: Record<StatusName, CardData["step"]> = {
  SUBMITTED: 1, HUMAN_REVIEW: 1, ROUTED: 2, REOPENED: 2, ASSIGNED: 3, IN_PROGRESS: 4, RESOLVED: 4, CLOSED: 5,
};
const TABS = {
  tA: () => true,
  tO: (v: PublicView) => v.status !== "CLOSED" && !v.can_confirm_resolution,
  // "needs your answer": confirm a fix, OR give the details the district's rules ask for (Extension 01)
  tY: (v: PublicView) => v.can_confirm_resolution || (v.questions?.length ?? 0) > 0,
  tC: (v: PublicView) => v.status === "CLOSED",
};
type Tab = keyof typeof TABS;

/** The citizen's complaints with tabs and details (also the dashboard's My complaints page). */
export function ComplaintList({ newest }: { newest: string | null }) {
  const { s, t, lang } = useSite();
  const { data, error, reload } = useLoad(myGrievances, newest ?? "");
  const [tab, setTab] = useState<Tab>("tA");
  const [open, setOpen] = useState<string | null>(null);
  const [saidNo, setSaidNo] = useState<string | null>(null); // pressed "No, not fixed" on this one
  const [saving, setSaving] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  if (error && !data) return <ErrorBox message={citizenError(error, t)} onRetry={reload} retryLabel={t.retry} />;
  if (!data) return <Spinner label={t.loading} />;

  async function fixed(id: string) {
    setSaving(id);
    setFailed(null);
    try {
      await sendFeedback(id, true, {});
      reload();
    } catch (err) {
      setFailed(citizenError(err, t));
    } finally {
      setSaving(null);
    }
  }
  const rows = data.filter(TABS[tab]);
  return (
    <>
      <div className="tabs" role="group" aria-label={s("nMine")}>
        {(Object.keys(TABS) as Tab[]).map((k) => (
          <button key={k} type="button" aria-pressed={k === tab} onClick={() => setTab(k)}>{s(k)}<span>{data.filter(TABS[k]).length}</span></button>
        ))}
      </div>
      {failed && <div className="mb-4"><ErrorBox message={failed} /></div>}
      <ul className="cs">
        {rows.length === 0 && <li className="none">{data.length ? s("none") : t.noComplaints}</li>}
        {rows.map((v) => {
          const id = v.grievance_id, on = open === id;
          return (
            <ComplaintCard key={id} s={s} c={{
              id, title: serviceName(lang, v.subcategory ?? v.category) || id, category: v.category, step: STEP[v.status], closed: v.status === "CLOSED",
              line: [id, v.department && serviceName(lang, v.department), STATUS_LABELS[lang][v.status] ?? v.status_label].filter(Boolean).join(" · "),
              due: v.sla_due_at ? formatDate(v.sla_due_at, lang, false) : null, fresh: id === newest,
            }}>
              {v.can_confirm_resolution && !on && (
                <div className="q">
                  <b>{s("isf")}</b>
                  <button type="button" className="bt" disabled={saving === id} onClick={() => void fixed(id)}>{s("yes")}</button>
                  <button type="button" className="bt gh" disabled={saving === id} onClick={() => { setSaidNo(id); setOpen(id); }}>{s("no")}</button>
                </div>
              )}
              {(v.questions?.length ?? 0) > 0 && !on && (
                <div className="q">
                  <b>{t.detailsNeeded}</b>
                  <button type="button" className="bt" onClick={() => { setSaidNo(null); setOpen(id); }}>{t.addDetails}</button>
                </div>
              )}
              <button type="button" className="more" aria-expanded={on} onClick={() => { setSaidNo(null); setOpen(on ? null : id); }}>{s(on ? "hide" : "details")}<Icon name="chev" /></button>
              {on && <div className="fold"><TrackingView view={v} proof="citizen" saidNo={saidNo === id} onChanged={reload} /></div>}
            </ComplaintCard>
          );
        })}
      </ul>
    </>
  );
}

/** Every complaint of this citizen: status and details only (after the SMS code). */
export default function MyComplaints({ newest = null, main = false }: { newest?: string | null; main?: boolean }) {
  const { s, t } = useSite();
  const citizen = useCitizen().status; // restored from the 30-day cookie after a reload
  const Title = main ? "h1" : "h2";
  return (
    <section className="mine" id="mine">
      <div className="w">
        <Title>{s("nMine")}</Title>
        <p className="lead">{s("mineP")}</p>
        {citizen === "ready" ? <ComplaintList newest={newest} /> : citizen === "anon" ? <CitizenAuthForm solo /> : <Spinner label={t.loading} />}
      </div>
    </section>
  );
}
