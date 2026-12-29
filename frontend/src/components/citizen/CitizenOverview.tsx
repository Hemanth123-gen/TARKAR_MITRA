"use client";
import Link from "next/link";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import Icon from "@/components/site/Icon";
import { useCitizen } from "@/hooks/useCitizen";
import { useLoad } from "@/hooks/useLoad";
import { citizenError } from "@/lib/errors";
import { useSite } from "@/lib/site-text";
import { myGrievances } from "@/services/complaint.service";

/** Overview: hello, three counts (open / need your answer / closed) and the way to a new complaint. */
export default function CitizenOverview() {
  const { s, t } = useSite();
  const c = useCitizen();
  const { data, error, reload } = useLoad(myGrievances, "overview");
  const name = c.status === "ready" ? c.me.name.split(" ")[0] : "";
  const open = data?.filter((v) => v.status !== "CLOSED" && !v.can_confirm_resolution).length ?? 0;
  const answer = data?.filter((v) => v.can_confirm_resolution).length ?? 0;
  const closed = data?.filter((v) => v.status === "CLOSED").length ?? 0;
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
            {answer > 0 && <p className="note-warm"><Icon name="warn" />{s("ovAnsP")}</p>}
            <Link className="bt gh" href="/citizen/complaints">{s("cAll")}<Icon name="chev" /></Link>
          </>
        )}
      <div className="newc">
        <div><h2>{s("ovNew")}</h2><p>{s("ovNewP")}</p></div>
        <Link className="bt big" href="/chat"><Icon name="mic" /><span>{s("speak")}</span></Link>
      </div>
    </>
  );
}
