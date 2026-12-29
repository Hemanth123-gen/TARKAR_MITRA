"use client";
// Extension 01: the questions the district's ACTIVE local rules ask for this kind of problem. Answers are checked
// again on the server with the active definitions; a missing answer never blocks filing (an officer follows up).
import type { Lang } from "@/lib/i18n";
import { api } from "@/services/api";

export interface PolicyQuestion {
  field_id: string; prompt: string; type: "text" | "integer" | "boolean" | "enum";
  min?: number; max?: number; choices?: string[]; invalid?: boolean;
}
export type AnswerValue = string | number | boolean;

// The policy files give English prompts; citizens read them in their own language. [mr, hi]
const PROMPTS: Record<string, [string, string]> = {
  landmark: ["जवळची सार्वजनिक खूण (उदा. शाळा, मंदिर, बस स्टॉप)", "नज़दीकी सार्वजनिक निशानी (जैसे स्कूल, मंदिर, बस स्टॉप)"],
  affected_sites: ["किती ठिकाणी समस्या आहे?", "कितनी जगहों पर समस्या है?"],
  recurring: ["हे आधी घडले आहे का?", "क्या यह पहले भी हुआ है?"],
  impact: ["समस्या किती पसरली आहे?", "समस्या कितनी फैली है?"],
  time_band: ["हे केव्हा घडले?", "यह कब हुआ?"],
  access_blocked: ["रस्ता / प्रवेश बंद झाला आहे का?", "क्या रास्ता / पहुँच बंद है?"],
  days_seen: ["किती दिवसांपासून आहे?", "कितने दिनों से है?"],
  channel: ["उत्तर कसे हवे?", "जवाब कैसे चाहिए?"],
};
const CHOICES: Record<string, [string, string, string]> = {
  single: ["One place", "एकाच ठिकाणी", "एक जगह"], street: ["Whole street", "संपूर्ण गल्ली", "पूरी गली"],
  area: ["Whole area", "संपूर्ण परिसर", "पूरा इलाका"], district: ["Whole district", "संपूर्ण जिल्हा", "पूरा ज़िला"],
  morning: ["Morning", "सकाळी", "सुबह"], afternoon: ["Afternoon", "दुपारी", "दोपहर"], night: ["Night", "रात्री", "रात"],
  portal: ["On this website", "या वेबसाइटवर", "इस वेबसाइट पर"], sms: ["SMS", "एसएमएस", "एसएमएस"], email: ["E-mail", "ई-मेल", "ई-मेल"],
};
const YES_NO: Record<Lang, [string, string]> = { en: ["Yes", "No"], mr: ["होय", "नाही"], hi: ["हाँ", "नहीं"] };
const COL: Record<Lang, number> = { en: 0, mr: 1, hi: 2 };

export const promptFor = (q: PolicyQuestion, lang: Lang) => (lang === "en" ? q.prompt : PROMPTS[q.field_id]?.[COL[lang] - 1] ?? q.prompt);
const choiceLabel = (c: string, lang: Lang) => CHOICES[c]?.[COL[lang]] ?? c;

export async function fetchQuestions(categoryId: string, taluka: string): Promise<PolicyQuestion[]> {
  const q = new URLSearchParams({ category_id: categoryId, ...(taluka ? { taluka } : {}) });
  return (await api<{ questions: PolicyQuestion[] }>(`/policy/questions?${q}`)).questions;
}

/** Only answers that are filled in (an empty box is "not answered", not an empty answer). */
export function cleanAnswers(a: Record<string, AnswerValue | "">): Record<string, AnswerValue> {
  return Object.fromEntries(Object.entries(a).filter(([, v]) => v !== "" && v !== undefined)) as Record<string, AnswerValue>;
}

export default function PolicyQuestions({ questions, answers, onChange, lang, title }: {
  questions: PolicyQuestion[]; answers: Record<string, AnswerValue | "">; onChange(id: string, v: AnswerValue | ""): void;
  lang: Lang; title: string;
}) {
  if (!questions.length) return null;
  return (
    <fieldset className="grid gap-3 rounded-2xl border border-[var(--line)] p-4">
      <legend className="px-1 font-semibold">{title}</legend>
      {questions.map((q) => {
        const id = `pq-${q.field_id}`;
        const v = answers[q.field_id] ?? "";
        return (
          <div key={q.field_id} className="grid gap-1">
            <label htmlFor={id} className="font-medium">{promptFor(q, lang)}</label>
            {q.type === "text" && (
              <input id={id} value={String(v)} maxLength={200} onChange={(e) => onChange(q.field_id, e.target.value)} />
            )}
            {q.type === "integer" && (
              <input id={id} type="number" inputMode="numeric" min={q.min} max={q.max} step={1} value={v === "" ? "" : String(v)}
                     onChange={(e) => onChange(q.field_id, e.target.value === "" ? "" : Number(e.target.value))} />
            )}
            {q.type === "boolean" && (
              <div role="radiogroup" aria-labelledby={id} id={id} className="flex gap-3">
                {[true, false].map((b) => (
                  <label key={String(b)} className="flex items-center gap-2">
                    <input type="radio" name={id} checked={v === b} onChange={() => onChange(q.field_id, b)} />
                    {YES_NO[lang][b ? 0 : 1]}
                  </label>
                ))}
              </div>
            )}
            {q.type === "enum" && (
              <select id={id} value={String(v)} onChange={(e) => onChange(q.field_id, e.target.value)}>
                <option value="">—</option>
                {(q.choices ?? []).map((c) => <option key={c} value={c}>{choiceLabel(c, lang)}</option>)}
              </select>
            )}
          </div>
        );
      })}
    </fieldset>
  );
}
