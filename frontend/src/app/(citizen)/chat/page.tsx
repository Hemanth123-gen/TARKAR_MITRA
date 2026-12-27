"use client";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import VoicePanel from "@/components/voice/VoicePanel";
import { useI18n } from "@/hooks/useI18n";
import { citizenError } from "@/lib/errors";
import { setDraft } from "@/lib/flow-store";
import { createDraft } from "@/services/complaint.service";
import type { Draft, VoiceExtras } from "@/types/api";

export default function ChatPage() {
  const { t, lang } = useI18n();
  const router = useRouter();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [touched, setTouched] = useState(false);
  const [channel, setChannel] = useState<"TEXT" | "VOICE">("TEXT");
  const boxRef = useRef<HTMLTextAreaElement>(null);
  const tooShort = text.trim().length < 10;

  async function submit() {
    setTouched(true);
    if (tooShort) {
      boxRef.current?.focus();
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const draft = await createDraft(text.trim(), lang, channel);
      setDraft(draft, lang, channel);
      router.push("/complaint");
    } catch (err) {
      setError(citizenError(err, t));
      setBusy(false);
    }
  }

  function onVoiceDraft(draft: Draft, extras: VoiceExtras) {
    setDraft(draft, lang, "VOICE", extras);
    router.push("/complaint");
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-brand-800">{t.chatTitle}</h1>
        <p className="mt-1">{t.chatIntro}</p>
      </div>
      <form
        className="card space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
        noValidate
      >
        <label htmlFor="complaint" className="field-label">{t.complaintLabel}</label>
        <textarea
          id="complaint"
          ref={boxRef}
          className="field min-h-40"
          value={text}
          maxLength={2000}
          placeholder={t.complaintPlaceholder}
          aria-invalid={touched && tooShort}
          aria-describedby="complaint-hint"
          onChange={(e) => {
            setText(e.target.value);
            setChannel("TEXT");
          }}
          disabled={busy}
        />
        <p id="complaint-hint" className={touched && tooShort ? "field-error" : "field-hint"}>
          {t.minChars} ({text.trim().length}/2000)
        </p>
        {error && <ErrorBox message={error} onRetry={() => void submit()} retryLabel={t.retry} />}
        {busy ? (
          <Spinner label={t.preparing} />
        ) : (
          <button type="submit" className="btn-primary w-full text-lg sm:w-auto">{t.continue} →</button>
        )}
      </form>
      <VoicePanel
        onDraft={onVoiceDraft}
        onUseTranscript={(s) => {
          setText(s);
          setChannel("VOICE");
          boxRef.current?.focus();
        }}
      />
    </div>
  );
}
