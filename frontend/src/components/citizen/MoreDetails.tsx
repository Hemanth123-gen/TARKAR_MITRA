"use client";
// Extension 01: after a rule change the district may need a few more details. The citizen answers here; the
// complaint keeps its number, date and history (nothing is filed again).
import { useState } from "react";
import PolicyQuestions, { cleanAnswers, type AnswerValue, type PolicyQuestion } from "@/components/citizen/PolicyQuestions";
import { useI18n } from "@/hooks/useI18n";
import { citizenError } from "@/lib/errors";
import { api } from "@/services/api";

export default function MoreDetails({ gid, questions, onSaved }: { gid: string; questions: PolicyQuestion[]; onSaved(): void }) {
  const { t, lang } = useI18n();
  const [answers, setAnswers] = useState<Record<string, AnswerValue | "">>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  if (!questions.length) return null;
  async function save() {
    const given = cleanAnswers(answers);
    if (!Object.keys(given).length) return;
    setBusy(true);
    setMsg(null);
    try {
      await api(`/citizen/grievances/${encodeURIComponent(gid)}/answers`, { method: "POST", auth: "citizen", body: { answers: given } });
      setMsg(t.detailsSaved);
      onSaved();
    } catch (err) {
      setMsg(citizenError(err, t));
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="card space-y-3 border-l-4 border-saffron-500" aria-labelledby={`md-${gid}`}>
      <h3 id={`md-${gid}`} className="text-lg font-semibold">{t.detailsNeeded}</h3>
      <PolicyQuestions questions={questions} answers={answers} lang={lang} title={t.moreQuestions}
                       onChange={(id, v) => setAnswers((a) => ({ ...a, [id]: v }))} />
      <button type="button" className="btn-primary" disabled={busy} onClick={() => void save()}>{busy ? t.loading : t.saveDetails}</button>
      {msg && <p role="status" className="font-semibold">{msg}</p>}
    </section>
  );
}
