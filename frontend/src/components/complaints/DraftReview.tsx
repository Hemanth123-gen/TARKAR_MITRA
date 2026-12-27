"use client";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import PrivacyNotice from "@/components/citizen/PrivacyNotice";
import AiLabel from "@/components/shared/AiLabel";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import { useI18n } from "@/hooks/useI18n";
import { citizenError } from "@/lib/errors";
import { getVoiceExtras, setCreated } from "@/lib/flow-store";
import { TALUKAS, type Dict } from "@/lib/i18n";
import { ApiError } from "@/services/api";
import { confirmDraft, getCategories } from "@/services/complaint.service";
import type { Category, Draft, DraftConfirmIn } from "@/types/api";
import { normalizeMobile } from "@/utils/format";

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function missingLabel(key: string, t: Dict): string {
  const map: Record<string, string> = {
    place: t.missing_place, problem: t.missing_problem, since_when: t.missing_since_when,
  };
  return map[key] ?? t.missing_details;
}

export default function DraftReview({ draft }: { draft: Draft }) {
  const { t, lang } = useI18n();
  const router = useRouter();
  const mustChoose = draft.needs_category_choice || !draft.ai_available;
  const [categories, setCategories] = useState<Category[] | null>(null);
  const [catError, setCatError] = useState(false);
  const [categoryId, setCategoryId] = useState(mustChoose ? "" : draft.category_id);
  const [taluka, setTaluka] = useState(draft.taluka ?? "");
  const [locality, setLocality] = useState(draft.locality ?? "");
  const [keep, setKeep] = useState<string[]>(draft.other_issues.map((o) => o.category_id));
  const [name, setName] = useState(() => getVoiceExtras()?.citizenName ?? ""); // spoken name: citizen can fix it
  const [mobile, setMobile] = useState("");
  const [email, setEmail] = useState("");
  const [consent, setConsent] = useState(false);
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const errorRef = useRef<HTMLDivElement>(null);

  const fetchCategories = () => getCategories().then(setCategories).catch(() => setCatError(true));
  const loadCategories = () => {
    setCatError(false);
    void fetchCategories();
  };
  useEffect(() => {
    void fetchCategories();
  }, []);

  const errors = useMemo(() => ({
    category: !categoryId ? t.errCategory : null,
    name: name.trim().length < 2 ? t.errName : null,
    mobile: normalizeMobile(mobile) ? null : t.errMobile,
    email: email.trim() && !EMAIL_RE.test(email.trim()) ? t.errEmail : null,
    consent: consent ? null : t.errConsent,
  }), [categoryId, name, mobile, email, consent, t]);
  const hasErrors = Object.values(errors).some(Boolean);

  const talukaOptions = TALUKAS.some((x) => x.en === taluka) || !taluka ? TALUKAS : [{ en: taluka, mr: taluka }, ...TALUKAS];
  const urgent = draft.urgency >= 4 || draft.danger_words.length > 0;

  async function submit() {
    setTried(true);
    if (hasErrors) {
      setTimeout(() => errorRef.current?.focus(), 0);
      return;
    }
    setBusy(true);
    setError(null);
    const body: DraftConfirmIn = {
      category_id: categoryId,
      taluka: taluka || undefined,
      locality: locality.trim() || undefined,
      name: name.trim(),
      mobile: normalizeMobile(mobile) ?? mobile,
      email: email.trim() || undefined,
      consent: true,
    };
    if (draft.other_issues.length > 0) body.keep_other_issues = keep;
    try {
      const created = await confirmDraft(draft.draft_id, body);
      setCreated(created);
      router.push("/confirmation");
    } catch (err) {
      setBusy(false);
      if (err instanceof ApiError && (err.status === 404 || err.status === 409)) setError(t.draftExpired);
      else setError(citizenError(err, t));
    }
  }

  const fieldErr = (k: keyof typeof errors) => (tried ? errors[k] : null);

  return (
    <form
      noValidate
      className="space-y-6"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      <section className="card space-y-4" aria-labelledby="ai-h">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="ai-h" className="text-lg font-bold">{t.summary}</h2>
          <AiLabel text={t.aiLabel} />
        </div>
        <p className="text-sm text-muted">{t.aiNote}</p>
        {mustChoose && <p className="rounded-lg bg-saffron-50 p-3 font-semibold text-saffron-700">{t.aiOffline}</p>}
        {draft.summary && <p className="rounded-lg bg-gray-50 p-3" lang="en">{draft.summary}</p>}
        {urgent && <p className="rounded-lg border-2 border-red-700 bg-red-50 p-3 font-semibold text-red-900">{t.urgentNotice}</p>}

        <div>
          <label htmlFor="category" className="field-label">{mustChoose ? t.chooseCategory : t.category}</label>
          {catError ? (
            <ErrorBox message={t.errNetwork} onRetry={loadCategories} retryLabel={t.retry} />
          ) : !categories ? (
            <Spinner label={t.loading} />
          ) : (
            <select
              id="category"
              className="field"
              value={categoryId}
              onChange={(e) => setCategoryId(e.target.value)}
              aria-invalid={!!fieldErr("category")}
              aria-describedby={fieldErr("category") ? "category-err" : undefined}
              lang="en"
            >
              <option value="">—</option>
              {categories.map((c) => (
                <option key={c.category_id} value={c.category_id}>
                  {c.category} — {c.subcategory}
                </option>
              ))}
            </select>
          )}
          {fieldErr("category") && <p id="category-err" className="field-error">{errors.category}</p>}
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="taluka" className="field-label">{t.taluka}</label>
            <select id="taluka" className="field" value={taluka} onChange={(e) => setTaluka(e.target.value)}>
              <option value="">{t.chooseTaluka}</option>
              {talukaOptions.map((x) => (
                <option key={x.en} value={x.en}>{lang === "en" ? x.en : `${x.mr} (${x.en})`}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="locality" className="field-label">{t.locality}</label>
            <input id="locality" className="field" value={locality} maxLength={120}
                   onChange={(e) => setLocality(e.target.value)} autoComplete="off" />
          </div>
        </div>
        {draft.missing.length > 0 && (
          <p className="text-sm">
            <span className="font-semibold">{t.missingInfo}</span>{" "}
            {[...new Set(draft.missing.map((m) => missingLabel(m, t)))].join(", ")}
          </p>
        )}
      </section>

      {draft.other_issues.length > 0 && (
        <fieldset className="card space-y-3">
          <legend className="px-1 text-lg font-bold">{t.otherIssuesTitle}</legend>
          <p className="text-sm text-muted">{t.otherIssuesHint}</p>
          <AiLabel text={t.aiLabel} />
          {draft.other_issues.map((o) => {
            const id = `other-${o.category_id}`;
            const checked = keep.includes(o.category_id);
            return (
              <div key={o.category_id} className="flex gap-3 rounded-lg border border-gray-200 p-3">
                <input
                  id={id}
                  type="checkbox"
                  className="mt-1 h-6 w-6 shrink-0 accent-brand-600"
                  checked={checked}
                  onChange={(e) =>
                    setKeep((k) => (e.target.checked ? [...k, o.category_id] : k.filter((x) => x !== o.category_id)))
                  }
                />
                <label htmlFor={id} className="cursor-pointer">
                  <span className="block font-semibold" lang="en">{o.category}{o.subcategory ? ` — ${o.subcategory}` : ""}</span>
                  <span className="block" lang="en">{o.summary}</span>
                  {o.department && <span className="block text-sm text-muted">{t.department}: <span lang="en">{o.department}</span></span>}
                </label>
              </div>
            );
          })}
        </fieldset>
      )}

      <fieldset className="card space-y-4">
        <legend className="px-1 text-lg font-bold">{t.yourDetails}</legend>
        <div>
          <label htmlFor="name" className="field-label">{t.name}</label>
          <input id="name" className="field" value={name} maxLength={80} autoComplete="name"
                 onChange={(e) => setName(e.target.value)} aria-invalid={!!fieldErr("name")}
                 aria-describedby={fieldErr("name") ? "name-err" : undefined} />
          {fieldErr("name") && <p id="name-err" className="field-error">{errors.name}</p>}
        </div>
        <div>
          <label htmlFor="mobile" className="field-label">{t.mobile}</label>
          <input id="mobile" className="field" value={mobile} inputMode="numeric" autoComplete="tel-national"
                 maxLength={16} onChange={(e) => setMobile(e.target.value)} aria-invalid={!!fieldErr("mobile")}
                 aria-describedby={`mobile-hint${fieldErr("mobile") ? " mobile-err" : ""}`} />
          <p id="mobile-hint" className="field-hint">{t.mobileHint}</p>
          {fieldErr("mobile") && <p id="mobile-err" className="field-error">{errors.mobile}</p>}
        </div>
        <div>
          <label htmlFor="email" className="field-label">{t.email}</label>
          <input id="email" type="email" className="field" value={email} maxLength={120} autoComplete="email"
                 onChange={(e) => setEmail(e.target.value)} aria-invalid={!!fieldErr("email")}
                 aria-describedby={fieldErr("email") ? "email-err" : undefined} />
          {fieldErr("email") && <p id="email-err" className="field-error">{errors.email}</p>}
        </div>
        <details className="rounded-lg border border-gray-200 p-3">
          <summary className="min-h-11 cursor-pointer font-semibold text-brand-700">{t.readPrivacy}</summary>
          <div className="mt-2"><PrivacyNotice lang={lang} /></div>
        </details>
        <div className="flex gap-3">
          <input id="consent" type="checkbox" className="mt-1 h-6 w-6 shrink-0 accent-brand-600" checked={consent}
                 onChange={(e) => setConsent(e.target.checked)} aria-invalid={!!fieldErr("consent")}
                 aria-describedby={fieldErr("consent") ? "consent-err" : undefined} />
          <label htmlFor="consent" className="cursor-pointer">
            {t.consentText}{" "}
            <a href="/privacy" target="_blank" rel="noopener" className="text-brand-700 underline">{t.footerPrivacy}</a>
          </label>
        </div>
        {fieldErr("consent") && <p id="consent-err" className="field-error">{errors.consent}</p>}
      </fieldset>

      <div ref={errorRef} tabIndex={-1} aria-live="assertive">
        {tried && hasErrors && (
          <ul className="rounded-lg border-2 border-red-700 bg-red-50 p-3 text-red-900">
            {Object.values(errors).filter(Boolean).map((m) => <li key={m}>• {m}</li>)}
          </ul>
        )}
        {error && (
          <ErrorBox
            message={error}
            onRetry={error === t.draftExpired ? () => router.push("/chat") : () => void submit()}
            retryLabel={error === t.draftExpired ? t.fileComplaint : t.retry}
          />
        )}
      </div>

      <div className="flex flex-wrap gap-3">
        {busy ? (
          <Spinner label={t.submitting} />
        ) : (
          <>
            <button type="submit" className="btn-primary text-lg">{t.submit}</button>
            <button type="button" className="btn-secondary" onClick={() => router.push("/chat")}>{t.back}</button>
          </>
        )}
      </div>
    </form>
  );
}
