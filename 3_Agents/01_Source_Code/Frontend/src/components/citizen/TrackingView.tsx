"use client";
import { useState } from "react";
import MoreDetails from "@/components/citizen/MoreDetails";
import ErrorBox from "@/components/shared/ErrorBox";
import StatusBadge from "@/components/shared/StatusBadge";
import { useI18n } from "@/hooks/useI18n";
import { citizenError } from "@/lib/errors";
import { fmt, STATUS_LABELS } from "@/lib/i18n";
import { serviceName } from "@/lib/site-text";
import { sendDispute, sendFeedback } from "@/services/complaint.service";
import type { PublicView } from "@/types/api";
import { formatDate } from "@/utils/format";

interface Props {
  view: PublicView;
  /** Proof of ownership for feedback/dispute: tracking token, or "citizen" (OTP login). Null = read-only (PIN). */
  proof: { token: string } | "citizen" | null;
  onChanged(): void;
  /** The citizen already pressed "not fixed": open the comment box at once. */
  saidNo?: boolean;
}

export default function TrackingView({ view, proof, onChanged, saidNo = false }: Props) {
  const { t, lang } = useI18n();
  const [answer, setAnswer] = useState<"yes" | "no" | null>(saidNo ? "no" : null);
  const [comment, setComment] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const token = proof && proof !== "citizen" ? proof.token : undefined;

  const progress = (() => {
    if (!view.overall_progress) return null;
    const m = view.overall_progress.match(/(\d+) of (\d+)/);
    return m ? { a: Number(m[1]), b: Number(m[2]) } : null;
  })();

  async function feedback(fixed: boolean) {
    setBusy(true);
    setError(null);
    try {
      await sendFeedback(view.grievance_id, fixed, { token, comment: fixed ? undefined : comment.trim() || undefined });
      setDone(fixed ? t.thanksFixed : t.reopened);
      onChanged();
    } catch (err) {
      setError(citizenError(err, t));
    } finally {
      setBusy(false);
    }
  }

  async function dispute() {
    if (reason.trim().length < 3) {
      setError(t.errValidation);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await sendDispute(view.grievance_id, reason.trim(), { token });
      setDone(t.reopened);
      setReason("");
      onChanged();
    } catch (err) {
      setError(citizenError(err, t));
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="space-y-4" aria-labelledby={`t-${view.grievance_id}`}>
      <div className="card space-y-2">
        <h2 id={`t-${view.grievance_id}`} className="text-lg">
          {t.ticketNumber}: <strong className="font-mono text-2xl">{view.grievance_id}</strong>
        </h2>
        <p aria-live="polite">
          {t.status}: <StatusBadge status={view.status} />
        </p>
        {view.category && (
          <p>{t.category}: {serviceName(lang, view.category)}{view.subcategory ? ` — ${serviceName(lang, view.subcategory)}` : ""}</p>
        )}
        {view.department && <p>{t.department}: {serviceName(lang, view.department)}</p>}
        <p>{t.submittedOn}: {formatDate(view.submitted_at, lang)}</p>
        {view.sla_due_at && (
          <p>{t.dueBy}: {formatDate(view.sla_due_at, lang)}<small className="block text-xs text-muted">{t.demoDeadline}</small></p>
        )}
      </div>
      {proof === "citizen" && view.questions && view.questions.length > 0 && (
        <MoreDetails gid={view.grievance_id} questions={view.questions} onSaved={onChanged} />
      )}

      {view.linked_tickets.length > 0 && (
        <section className="card space-y-3" aria-labelledby={`p-${view.grievance_id}`}>
          <h3 id={`p-${view.grievance_id}`} className="font-bold">{t.otherParts}</h3>
          {progress && (
            <div>
              <p className="font-semibold">{t.overallProgress}: {fmt(t.partsResolved, progress)}</p>
              <div className="mt-1 h-3 w-full overflow-hidden rounded-full bg-gray-200" role="progressbar"
                   aria-valuemin={0} aria-valuemax={progress.b} aria-valuenow={progress.a}
                   aria-label={t.overallProgress}>
                <div className="h-full bg-brand-600" style={{ width: `${(progress.a / Math.max(1, progress.b)) * 100}%` }} />
              </div>
            </div>
          )}
          <ul className="space-y-2">
            {[{ grievance_id: view.grievance_id, department: view.department, status: view.status, is_main: false, current: true },
              ...view.linked_tickets.map((x) => ({ ...x, current: false }))].map((x) => (
              <li key={x.grievance_id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-gray-200 p-2">
                <span>
                  <span className="font-mono font-semibold">{x.grievance_id}</span>
                  {x.current && <span className="ml-1 text-sm text-muted">({t.thisTicket})</span>}
                  {x.department && <span className="block text-sm text-muted">{serviceName(lang, x.department)}</span>}
                </span>
                <StatusBadge status={x.status} />
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="card" aria-labelledby={`tl-${view.grievance_id}`}>
        <h3 id={`tl-${view.grievance_id}`} className="mb-3 font-bold">{t.timeline}</h3>
        <ol className="relative space-y-4 border-l-4 border-brand-100 pl-5">
          {view.timeline.map((s, i) => (
            <li key={i} className="relative">
              <span className="absolute -left-[1.85rem] top-1 h-4 w-4 rounded-full border-4 border-white bg-brand-600" aria-hidden="true" />
              <p className="font-semibold">{STATUS_LABELS[lang][s.status] ?? s.label}</p>
              <p className="text-sm text-muted">{formatDate(s.at, lang)}</p>
            </li>
          ))}
        </ol>
      </section>

      <div aria-live="polite">
        {done && <p role="status" className="rounded-lg border-2 border-brand-600 bg-brand-50 p-3 font-semibold">{done}</p>}
        {error && <ErrorBox message={error} />}
      </div>

      {!done && view.can_confirm_resolution && (
        <section className="card space-y-3 border-2 border-brand-600" aria-labelledby={`f-${view.grievance_id}`}>
          <h3 id={`f-${view.grievance_id}`} className="text-lg font-bold">{t.isItFixed}</h3>
          {proof === null ? (
            <p>{t.pinNoActions}</p>
          ) : (
            <>
              <div className="flex flex-wrap gap-3">
                <button type="button" className="btn-primary text-lg" disabled={busy}
                        onClick={() => {
                          setAnswer("yes");
                          void feedback(true);
                        }}>
                  {t.yesFixed}
                </button>
                <button type="button" className="btn-secondary text-lg" disabled={busy}
                        aria-expanded={answer === "no"} onClick={() => setAnswer("no")}>
                  {t.notFixed}
                </button>
              </div>
              {answer === "no" && (
                <div className="space-y-2">
                  <label htmlFor={`c-${view.grievance_id}`} className="field-label">{t.whatIsWrong}</label>
                  <textarea id={`c-${view.grievance_id}`} className="field min-h-24" maxLength={500} value={comment} autoFocus
                            onChange={(e) => setComment(e.target.value)} />
                  <button type="button" className="btn-danger" disabled={busy} onClick={() => void feedback(false)}>
                    {t.sendAnswer}
                  </button>
                </div>
              )}
            </>
          )}
        </section>
      )}

      {!done && view.can_dispute && !view.can_confirm_resolution && (
        <section className="card space-y-3" aria-labelledby={`d-${view.grievance_id}`}>
          <h3 id={`d-${view.grievance_id}`} className="text-lg font-bold">{t.disputeTitle}</h3>
          {proof === null ? (
            <p>{t.disputeNeedsLink}</p>
          ) : (
            <>
              <p className="text-sm text-muted">{t.disputeHint}</p>
              <label htmlFor={`r-${view.grievance_id}`} className="field-label">{t.disputeReason}</label>
              <textarea id={`r-${view.grievance_id}`} className="field min-h-24" maxLength={500} value={reason}
                        onChange={(e) => setReason(e.target.value)} />
              <button type="button" className="btn-danger" disabled={busy || reason.trim().length < 3}
                      onClick={() => void dispute()}>
                {t.disputeSend}
              </button>
            </>
          )}
        </section>
      )}
    </article>
  );
}
