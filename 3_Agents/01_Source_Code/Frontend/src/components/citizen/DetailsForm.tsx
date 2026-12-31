"use client";
import { useState } from "react";
import { setCitizenMe } from "@/lib/citizen-store";
import { citizenError } from "@/lib/errors";
import { LANGS } from "@/lib/i18n";
import { useSite } from "@/lib/site-text";
import { ApiError } from "@/services/api";
import { updateMyDetails } from "@/services/auth.service";
import type { CitizenDetails, Gender } from "@/types/api";

const GENDERS: Gender[] = ["female", "male", "other", "prefer_not"];

/** My details: name, e-mail (required: receipts and updates go there), age (optional, 18+), gender, language. */
export default function DetailsForm({ mode, initial, onDone, flat = false }: {
  mode: "complete" | "edit"; initial?: Partial<CitizenDetails>; onDone?(): void; flat?: boolean;
}) {
  const { s, t, lang } = useSite();
  const [name, setName] = useState(initial?.name ?? "");
  const [age, setAge] = useState(initial?.age ? String(initial.age) : "");
  const [email, setEmail] = useState(initial?.email ?? "");
  const [gender, setGender] = useState<Gender | "">(initial?.gender ?? "");
  const [language, setLanguage] = useState<CitizenDetails["language"]>(
    (initial?.language as CitizenDetails["language"]) ?? lang);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  async function submit() {
    const years = age ? Number(age) : null;
    if (name.trim().length < 2) return setError(t.errName);
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) return setError(s("eEmail"));
    if (years !== null && (!Number.isInteger(years) || years < 18 || years > 120)) return setError(s("ageErr"));
    const details: CitizenDetails = { name: name.trim(), age: years, gender: gender || null, language, email: email.trim() };
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      setCitizenMe(await updateMyDetails(details));
      setSaved(mode === "edit");
      onDone?.();
    } catch (err) {
      setError(err instanceof ApiError && err.status === 422 && years !== null && years < 18 ? s("ageErr") : citizenError(err, t));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className={`acf${flat ? " flat" : ""}`} noValidate onSubmit={(e) => { e.preventDefault(); if (!busy) void submit(); }}>
      {mode !== "edit" && <div><h3>{s("ndH")}</h3><p className="sub">{s("ndP")}</p></div>}
      <div><label htmlFor="acc-name">{s("fName")}</label>
        <input id="acc-name" value={name} maxLength={80} autoComplete="name" onChange={(e) => setName(e.target.value)} /></div>
      <div><label htmlFor="acc-email">{s("emailL")}</label>
        <input id="acc-email" type="email" value={email} maxLength={120} autoComplete="email" onChange={(e) => setEmail(e.target.value)} />
        <small className="hint2">{s("emailH")}</small></div>
      <div className="row2">
        <div><label htmlFor="acc-age">{s("fAge")}</label>
          <input id="acc-age" value={age} inputMode="numeric" maxLength={3} onChange={(e) => setAge(e.target.value.replace(/\D/g, ""))} /></div>
        <div><label htmlFor="acc-gender">{s("fGender")}</label>
          <select id="acc-gender" value={gender} onChange={(e) => setGender(e.target.value as Gender | "")}>
            <option value="">{s("g_none")}</option>
            {GENDERS.map((g) => <option key={g} value={g}>{s(`g_${g}`)}</option>)}
          </select></div>
      </div>
      <div><label htmlFor="acc-lang">{s("fLang")}</label>
        <select id="acc-lang" value={language} onChange={(e) => setLanguage(e.target.value as CitizenDetails["language"])}>
          {LANGS.map((l) => <option key={l.code} value={l.code} lang={l.code}>{l.label}</option>)}
        </select></div>
      <p role="status" className={error ? "bad" : saved ? "ok" : "sub"}>{error ?? (saved ? s("saved") : "")}</p>
      <button className="bt" type="submit" disabled={busy}>{busy ? t.loading : s("save")}</button>
    </form>
  );
}
