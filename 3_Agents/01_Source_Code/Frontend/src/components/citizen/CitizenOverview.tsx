"use client";
import Link from "next/link";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import Icon from "@/components/site/Icon";
import { useCitizen } from "@/hooks/useCitizen";
import { useLoad } from "@/hooks/useLoad";
import { citizenError } from "@/lib/errors";
import { STATUS_LABELS } from "@/lib/i18n";
import { lookOf } from "@/lib/problems";
import { serviceName, useSite } from "@/lib/site-text";
import { myGrievances } from "@/services/complaint.service";
import type { PublicView } from "@/types/api";
import { formatDate } from "@/utils/format";

const STEPS = [1, 2, 3, 4, 5] as const;
const LATEST = 4;

const lastChange = (v: PublicView) => v.timeline.at(-1)?.at ?? v.submitted_at;
/** Same groups as the tabs on My complaints. */
const needsAnswer = (v: PublicView) => v.can_confirm_resolution || (v.questions?.length ?? 0) > 0;

/** Overview: hello, three counts, the latest changes to the citizen's complaints, how a complaint moves, new complaint. */
export default function CitizenOverview() {
  const { s, t, lang } = useSite();
  const c = useCitizen();
  const { data, error, reload } = useLoad(myGrievances, "overview");
  const name = c.status === "ready" ? (c.me.name || c.me.username || "").split(" ")[0] : "";
  const open = data?.filter((v) => v.status !== "CLOSED" && !v.can_confirm_resolution).length ?? 0;
  const answer = data?.filter(needsAnswer).length ?? 0;
  const confirm = data?.filter((v) => v.can_confirm_resolution).length ?? 0;
  const closed = data?.filter((v) => v.status === "CLOSED").length ?? 0;
  const latest = [...(data ?? [])].sort((a, b) => lastChange(b).localeCompare(lastChange(a))).slice(0, LATEST);
  return (
    <>
      <h1>{s("hiN").replace("{n}", name)}</h1>
      <p className="lead">{s("ovP")}</p>
      {error && !data ? <ErrorBox message={citizenError(error, t)} onRetry={reload} retryLabel={t.retry} />
        : !data ? <Spinner label={t.loading} /> : (
          <>
            <div className="stats">
              <Link href="/citizen/complaints"><b>{open}</b><span>{s("cOpen")}</span></Link>
              <Link href="/citizen/complaints" className={answer ? "warm" : ""}><b>{answer}</b><span>{s("cAns")}</span></Link>
              <Link href="/citizen/complaints"><b>{closed}</b><span>{s("cClosed")}</span></Link>
            </div>
            {confirm > 0 && <p className="note-warm"><Icon name="warn" />{s("ovAnsP")}</p>}
            <div className="ovg">
              <section className="ovc" aria-labelledby="ov-last">
                <h2 id="ov-last">{s("ovLast")}</h2>
                {latest.length === 0 ? <p className="sub">{s("ovNone")}</p> : (
                  <ul className="ovl">
                    {latest.map((v) => {
                      const { color, icon } = lookOf(v.category);
                      return (
                        <li key={v.grievance_id}>
                          <Link href="/citizen/complaints">
                            <span className="ci" style={{ color: color[0], background: color[1] }}><Icon name={icon} /></span>
                            <span className="ovt">
                              <b>{serviceName(lang, v.subcategory ?? v.category) || v.grievance_id}</b>
                              <span>{v.grievance_id} · {STATUS_LABELS[lang][v.status] ?? v.status_label}</span>
                            </span>
                            <span className="ovr">
                              {needsAnswer(v) && <em>{s("cAns")}</em>}
                              <small>{s("ovUpd").replace("{d}", formatDate(lastChange(v), lang, false))}</small>
                            </span>
                          </Link>
                        </li>
                      );
                    })}
                  </ul>
                )}
                {data.length > 0 && <Link className="bt gh" href="/citizen/complaints">{s("cAll")}<Icon name="chev" /></Link>}
              </section>
              <section className="ovc" aria-labelledby="ov-how">
                <h2 id="ov-how">{s("ovHow")}</h2>
                <ol className="ovh">
                  {STEPS.map((i) => <li key={i}><b>{s(`st${i}`)}</b><span>{s(`hw${i}`)}</span></li>)}
                </ol>
                <p className="ovo"><Icon name="ok" />{s("ovOnly")}</p>
              </section>
            </div>
          </>
        )}
      <div className="newc">
        <div><h2>{s("ovNew")}</h2><p>{s("ovNewP")}</p></div>
        <Link className="bt big" href="/chat"><Icon name="mic" /><span>{s("speak")}</span></Link>
      </div>
    </>
  );
}
