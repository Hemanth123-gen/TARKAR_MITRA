"use client";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import PolicyQuestions, { cleanAnswers, fetchQuestions, type AnswerValue, type PolicyQuestion } from "@/components/citizen/PolicyQuestions";
import PrivacyNotice from "@/components/citizen/PrivacyNotice";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import Icon from "@/components/site/Icon";
import { citizenError } from "@/lib/errors";
import { isConnectionProblem, savePending, sendPending } from "@/lib/pending-submit";
import { placeName } from "@/lib/home-text";
import { TALUKAS, type Dict } from "@/lib/i18n";
import { chosenProblem, PROBLEMS } from "@/lib/problems";
import { citizenMobile } from "@/lib/session";
import { serviceName, useSite } from "@/lib/site-text";
import { useCitizen } from "@/hooks/useCitizen";
import { ApiError } from "@/services/api";
import { confirmDraft, getCategories } from "@/services/complaint.service";
import type { Category, Draft, DraftConfirmIn, GrievanceCreated } from "@/types/api";
import { normalizeMobile } from "@/utils/format";

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function missingLabel(key: string, t: Dict): string {
  const map: Record<string, string> = { place: t.missing_place, problem: t.missing_problem, since_when: t.missing_since_when };
  return map[key] ?? t.missing_details;
}

/** One line of the letter. An empty line that matters is amber and says "Missing". */
function Line({ id, label, missing = false, error, children }: { id: string; label: string; missing?: boolean; error?: string | null; children: ReactNode }) {
  const { s } = useSite();
  return (
    <div className={`fd ${missing ? "miss" : "ok"}`}>
      <small><label htmlFor={id}>{label}</label>{missing && <em><Icon name="warn" />{s("miss")}</em>}</small>
      {children}
      {error && <p id={`${id}-err`} className="why">{error}</p>}
    </div>
  );
}

/** The complaint as a letter: AI wrote it, the citizen corrects it, and nothing is sent before they confirm. */
export default function DraftLetter({ draft, words, spokenName, onSent, onCancel, onExpired }: {
  draft: Draft; words: string; spokenName: string; onSent(created: GrievanceCreated): void; onCancel(): void; onExpired(): void;
}) {
  const { s, t, lang } = useSite();
  const mustChoose = draft.needs_category_choice || !draft.ai_available;
  const [categories, setCategories] = useState<Category[] | null>(null);
  const [catError, setCatError] = useState(false);
  const [categoryId, setCategoryId] = useState(() => {
    if (!mustChoose) return draft.category_id;
    const chosen = chosenProblem(); // the citizen's own choice on the landing page
    return chosen ? PROBLEMS[chosen].category : "";
  });
  const [taluka, setTaluka] = useState(draft.taluka ?? "");
  const [locality, setLocality] = useState(draft.locality ?? "");
  const [keep, setKeep] = useState<string[]>(draft.other_issues.map((o) => o.category_id));
  const citizen = useCitizen();
  // said aloud, or saved in the citizen's account: the citizen can correct it
  const [name, setName] = useState(() => spokenName || (citizen.status === "ready" ? citizen.me.name : ""));
  // the account's own number: a complaint is always filed with it (the server uses it too)
  const mobile = citizen.status === "ready" ? citizen.me.full_mobile ?? citizenMobile() ?? "" : citizenMobile() ?? "";
  const [email, setEmail] = useState(() => (citizen.status === "ready" ? citizen.me.email ?? "" : ""));
  const [consent, setConsent] = useState(false);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [expired, setExpired] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [waiting, setWaiting] = useState(false); // Extension 05: saved on the phone, sent when back online
  const form = useRef<HTMLFormElement>(null);

  const fetchCategories = () => getCategories().then(setCategories).catch(() => setCatError(true));
  useEffect(() => { void fetchCategories(); }, []);
  // the questions the district's active local rules ask for this problem (and taluka)
  const qKey = categoryId ? `${categoryId}|${taluka}` : "";
  const [fetched, setFetched] = useState<{ key: string; q: PolicyQuestion[] }>({ key: "", q: [] });
  const questions = fetched.key === qKey ? fetched.q : [];
  const [answers, setAnswers] = useState<Record<string, AnswerValue | "">>(() => ({ ...(draft.answers ?? {}) })); // spoken answers
  useEffect(() => {
    if (!waiting) return;
    let live = true;
    const tryAgain = () => {
      void sendPending().then((r) => {
        if (!live || r === "wait") return;
        setWaiting(false);
        if (r && r !== "gone") onSent(r);
        else { setBusy(false); setExpired(true); setError(t.draftExpired); }
      });
    };
    window.addEventListener("online", tryAgain);
    const timer = setInterval(tryAgain, 15000);
    return () => { live = false; window.removeEventListener("online", tryAgain); clearInterval(timer); };
  }, [waiting, onSent, t]);
  useEffect(() => {
    if (!qKey) return;
    let live = true;
    fetchQuestions(categoryId, taluka).then((q) => { if (live) setFetched({ key: qKey, q }); })
      .catch(() => { if (live) setFetched({ key: qKey, q: [] }); });
    return () => { live = false; };
  }, [qKey, categoryId, taluka]);

  const errors = useMemo(() => ({
    category: categoryId ? null : t.errCategory,
    name: name.trim().length < 2 ? t.errName : null,
    mobile: normalizeMobile(mobile) ? null : t.errMobile,
    email: EMAIL_RE.test(email.trim()) ? null : t.errEmail,
    consent: consent ? null : t.errConsent,
  }), [categoryId, name, mobile, email, consent, t]);
  const shown = (k: keyof typeof errors) => (tried ? errors[k] : null);
  const describe = (k: keyof typeof errors, id: string) => ({ "aria-invalid": !!shown(k), "aria-describedby": shown(k) ? `${id}-err` : undefined });
  const category = categories?.find((c) => c.category_id === categoryId);
  const talukas = !taluka || TALUKAS.some((x) => x.en === taluka) ? TALUKAS : [{ en: taluka, mr: taluka }, ...TALUKAS];
  const urgent = draft.urgency >= 4 || draft.danger_words.length > 0;

  async function submit() {
    setTried(true);
    if (Object.values(errors).some(Boolean)) {
      setTimeout(() => form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus(), 0);
      return;
    }
    setBusy(true);
    setError(null);
    const body: DraftConfirmIn = {
      category_id: categoryId, taluka: taluka || undefined, locality: locality.trim() || undefined,
      name: name.trim(), mobile: normalizeMobile(mobile) ?? mobile, email: email.trim(), consent: true,
    };
    if (draft.other_issues.length > 0) body.keep_other_issues = keep;
    const given = cleanAnswers(answers);
    if (Object.keys(given).length) body.answers = given;
    try {
      onSent(await confirmDraft(draft.draft_id, body));
    } catch (err) {
      if (isConnectionProblem(err)) { // Extension 05: keep it on the phone and send it when the network is back
        savePending({ draftId: draft.draft_id, body, at: Date.now() });
        setWaiting(true);
        return;
      }
      setBusy(false);
      const over = err instanceof ApiError && (err.status === 404 || err.status === 409);
      setExpired(over);
      setError(over ? t.draftExpired : citizenError(err, t));
    }
  }

  return (
    <form ref={form} className="grid gap-3" noValidate onSubmit={(e) => { e.preventDefault(); if (!busy) void submit(); }}>
      <header><h2 id="letter-title" tabIndex={-1}>{s("dT")}</h2><button className="x" type="button" disabled={busy} onClick={onCancel}>{s("cancel")}</button></header>
      {words && <p className="wd"><b>{s("said")}</b>{words}</p>}
      {!draft.ai_available ? <p className="warn">{t.aiOffline}</p> : mustChoose ? <p className="warn">{t.pickType}</p> : null}
      {!mustChoose && draft.summary && <p className="wd" lang="en">{draft.summary}</p>}
      {urgent && <p className="warn red">{t.urgentNotice}</p>}
      {draft.other_issues.length > 0 && <p className="warn">{t.manyProblems.replace("{n}", String(draft.other_issues.length + 1))}</p>}

      <Line id="category" label={s("kP")} missing={!categoryId} error={shown("category")}>
        {catError ? <ErrorBox message={t.errNetwork} onRetry={() => { setCatError(false); void fetchCategories(); }} retryLabel={t.retry} />
          : !categories ? <Spinner label={t.loading} /> : (
            <select id="category" value={categoryId} onChange={(e) => setCategoryId(e.target.value)} {...describe("category", "category")}>
              <option value="">{s("pick")}</option>
              {[...new Set(categories.map((c) => c.category))].map((g) => (
                <optgroup key={g} label={serviceName(lang, g)}>
                  {categories.filter((c) => c.category === g).map((c) => <option key={c.category_id} value={c.category_id}>{serviceName(lang, c.subcategory)}</option>)}
                </optgroup>
              ))}
            </select>
          )}
      </Line>
      <Line id="taluka" label={t.taluka} missing={!taluka}>
        <select id="taluka" value={taluka} onChange={(e) => setTaluka(e.target.value)}>
          <option value="">{s("pick")}</option>
          {talukas.map((x) => <option key={x.en} value={x.en}>{lang === "en" ? x.en : placeName(lang, x.en)}</option>)}
        </select>
      </Line>
      <Line id="locality" label={t.locality} missing={!locality.trim() && draft.missing.includes("place")}>
        <input id="locality" value={locality} maxLength={120} autoComplete="off" onChange={(e) => setLocality(e.target.value)} />
      </Line>
      <PolicyQuestions questions={questions} answers={answers} lang={lang} title={t.moreQuestions}
                       onChange={(id, v) => setAnswers((a) => ({ ...a, [id]: v }))} />
      {draft.problem_since && <div className="fd"><small>{s("kS")}</small><b>{draft.problem_since}</b></div>}
      <div className="two">
        <div className="fd"><small>{s("kD")}</small><b>{category ? serviceName(lang, category.responsible_department) : "–"}</b></div>
        <div className="fd"><small>{s("kT")}</small><b>{category ? `${category.sla_days} ${s(category.sla_days > 1 ? "days" : "day")}` : "–"}</b></div>
      </div>
      {category?.identity_hiding && <p className="hid"><Icon name="lock" />{s("hid")}</p>}
      {draft.missing.some((m) => m !== "place") && (
        <p className="note !mt-0">{t.missingInfo} {[...new Set(draft.missing.filter((m) => m !== "place").map((m) => missingLabel(m, t)))].join(", ")}</p>
      )}

      {draft.other_issues.length > 0 && (
        <fieldset className="grid gap-2">
          <legend className="mb-1 font-semibold">{t.otherIssuesTitle}</legend>
          <p className="note !mt-0">{t.otherIssuesHint}</p>
          {draft.other_issues.map((o) => (
            <label key={o.category_id} className="part">
              <input type="checkbox" checked={keep.includes(o.category_id)}
                     onChange={(e) => setKeep((k) => (e.target.checked ? [...k, o.category_id] : k.filter((x) => x !== o.category_id)))} />
              <span><b>{serviceName(lang, o.subcategory ?? o.category)}</b><span lang="en">{o.summary}</span>{o.department && <span className="note !mt-0 block">{serviceName(lang, o.department)}</span>}</span>
            </label>
          ))}
        </fieldset>
      )}

      <Line id="name" label={t.name} missing={!name.trim()} error={shown("name")}>
        <input id="name" value={name} maxLength={80} autoComplete="name" onChange={(e) => setName(e.target.value)} {...describe("name", "name")} />
      </Line>
      <Line id="mobile" label={t.mobile} missing={!mobile.trim()} error={shown("mobile")}>
        <input id="mobile" value={mobile} readOnly inputMode="numeric" autoComplete="tel-national" maxLength={16} {...describe("mobile", "mobile")} />
      </Line>
      <Line id="email" label={t.email} missing={!email.trim()} error={shown("email")}>
        <input id="email" type="email" value={email} maxLength={120} autoComplete="email" onChange={(e) => setEmail(e.target.value)} {...describe("email", "email")} />
      </Line>

      <details><summary>{t.readPrivacy}</summary><div className="mt-2 text-base"><PrivacyNotice lang={lang} /></div></details>
      <label className="ck">
        <input id="consent" type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} {...describe("consent", "consent")} />
        <span>{t.consentText}</span>
      </label>
      {shown("consent") && <p id="consent-err" className="font-semibold text-red-700">{errors.consent}</p>}
      {waiting && <p role="status" className="warn">{t.sendLater}</p>}
      {error && <ErrorBox message={error} onRetry={expired ? onExpired : () => void submit()} retryLabel={expired ? t.fileComplaint : t.retry} />}
      {busy ? <Spinner label={t.submitting} /> : <button className="bt" type="submit"><Icon name="ok" />{s("conf")}</button>}
    </form>
  );
}
