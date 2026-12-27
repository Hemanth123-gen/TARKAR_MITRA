"use client";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { useI18n } from "@/hooks/useI18n";
import { VoiceSession, voiceSupported, type VoiceMode, type VoicePhase } from "@/services/voice.service";
import type { Draft, VoiceExtras } from "@/types/api";

const noopSubscribe = () => () => {};

interface Props {
  /** The voice agent produced a draft: go to the confirmation screen. */
  onDraft(draft: Draft, extras: VoiceExtras): void;
  /** Copy the (edited) transcript into the typing box. */
  onUseTranscript(text: string): void;
}

export default function VoicePanel({ onDraft, onUseTranscript }: Props) {
  const { t, lang } = useI18n();
  const [phase, setPhase] = useState<VoicePhase>("idle");
  const [transcript, setTranscript] = useState("");
  const [partial, setPartial] = useState("");
  const [replies, setReplies] = useState<string[]>([]);
  const [latency, setLatency] = useState<number | null>(null);
  const [mode, setMode] = useState<VoiceMode | null>(null);
  const [error, setError] = useState<string | null>(null);
  const session = useRef<VoiceSession | null>(null);
  const onDraftRef = useRef(onDraft);

  useEffect(() => {
    onDraftRef.current = onDraft;
  }, [onDraft]);

  // hang up when leaving the page
  useEffect(() => () => session.current?.stop(), []);

  const supported = useSyncExternalStore(noopSubscribe, voiceSupported, () => true);

  async function startTalking() {
    setError(null);
    setReplies([]);
    setPartial("");
    setLatency(null);
    const s = new VoiceSession(lang, {
      onPhase: setPhase,
      onTranscript: (text, final) => {
        if (final) {
          setTranscript((prev) => (prev ? `${prev} ${text}` : text).slice(0, 2000));
          setPartial("");
        } else {
          setPartial(text);
        }
      },
      onSay: (text) => setReplies((r) => [...r.slice(-4), text]),
      onDraft: (d, extras) => {
        session.current?.stop();
        onDraftRef.current(d, extras);
      },
      onLatency: setLatency,
      onMode: setMode,
      onError: (kind, message) => {
        if (kind === "denied") setError(t.micDenied);
        else if (message === "text-only") setError(t.micTextOnly);
        else if (kind === "unavailable") setError(t.micUnavailable);
        else setError(t.micUnavailable);
      },
    });
    session.current = s;
    await s.start();
  }

  const active = phase === "connecting" || phase === "listening" || phase === "thinking" || phase === "speaking";
  const phaseText: Record<VoicePhase, string> = {
    idle: "", closed: "", connecting: t.micConnecting, listening: t.micListening, thinking: t.micThinking,
    speaking: t.micSpeaking,
  };

  if (!supported) {
    return <p className="rounded-lg bg-gray-100 p-3 text-muted">{t.micUnavailable}</p>;
  }

  return (
    <section aria-labelledby="voice-h" className="card space-y-4">
      <h2 id="voice-h" className="text-lg font-bold">{t.orSpeak}</h2>
      <div className="flex flex-wrap items-center gap-3">
        {!active ? (
          <button type="button" onClick={startTalking} className="btn-primary min-h-14 px-6 text-lg">
            <MicIcon /> {t.micStart}
          </button>
        ) : (
          <>
            <button
              type="button"
              onClick={() => session.current?.end()}
              disabled={phase !== "listening" && phase !== "speaking"}
              className="btn-primary min-h-14 px-6 text-lg"
            >
              ✓ {t.micStop}
            </button>
            <button type="button" onClick={() => session.current?.stop()} className="btn-danger min-h-14 px-6">
              ■ {t.micHangUp}
            </button>
          </>
        )}
      </div>

      <div aria-live="polite" role="status" className="min-h-7">
        {active && (
          <span className="inline-flex items-center gap-2 font-semibold text-brand-700">
            <span className={`inline-block h-3 w-3 rounded-full ${
              phase === "listening" ? "animate-pulse bg-red-600" : phase === "speaking" ? "bg-brand-600" : "bg-saffron-500"
            }`} aria-hidden="true" />
            {phaseText[phase]}
          </span>
        )}
        {mode && active && <span className="ml-3 text-sm text-muted">({mode})</span>}
      </div>

      {error && <p role="alert" className="rounded-lg border-2 border-saffron-700 bg-saffron-50 p-3 font-semibold text-saffron-700">{error}</p>}

      {(transcript || partial) && (
        <div>
          <label htmlFor="voice-transcript" className="field-label">{t.transcriptLabel}</label>
          <textarea
            id="voice-transcript"
            className="field min-h-24"
            value={transcript}
            maxLength={2000}
            onChange={(e) => setTranscript(e.target.value)}
          />
          {partial && <p aria-live="polite" className="mt-1 italic text-muted">{partial}</p>}
          <button type="button" className="btn-secondary btn-sm mt-2" disabled={!transcript.trim()}
                  onClick={() => onUseTranscript(transcript.trim())}>
            {t.useTranscript}
          </button>
        </div>
      )}

      {replies.length > 0 && (
        <div aria-live="polite" className="space-y-2">
          <p className="font-semibold">{t.replyLabel}:</p>
          {replies.map((r, i) => (
            <p key={i} className="rounded-lg bg-brand-50 p-3">{r}</p>
          ))}
        </div>
      )}
      {latency !== null && (
        <p className="text-sm text-muted">{t.responseTime}: {Math.round(latency)} ms</p>
      )}
    </section>
  );
}

function MicIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path fill="currentColor" d="M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.9V21h2v-3.1A7 7 0 0 0 19 11z" />
    </svg>
  );
}
