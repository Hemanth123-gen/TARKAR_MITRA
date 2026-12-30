"use client";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import type { Speech } from "@/components/site/OfficerPhoto";
import { useI18n } from "@/hooks/useI18n";
import { VoiceSession, voiceSupported, type VoicePhase } from "@/services/voice.service";
import type { Draft, VoiceExtras } from "@/types/api";

const noop = () => () => {};

/** One spoken conversation with the officer, as React state. `onDraft` gets the draft, the citizen's own words and the spoken name. */
export function useVoice(onDraft: (draft: Draft, words: string, name: string) => void) {
  const { lang, t } = useI18n();
  const supported = useSyncExternalStore(noop, voiceSupported, () => true);
  const [phase, setPhase] = useState<VoicePhase>("idle");
  const [line, setLine] = useState<string | null>(null); // what the officer says
  const [speech, setSpeech] = useState<Speech | null>(null);
  const [words, setWords] = useState(""); // what the citizen said, all turns together
  const [partial, setPartial] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [muted, setMuted] = useState(false);
  const [readback, setReadback] = useState<VoiceExtras["readback"]>(null); // the draft, read aloud
  const session = useRef<VoiceSession | null>(null);
  const said = useRef("");
  const draftRef = useRef(onDraft);
  useEffect(() => { draftRef.current = onDraft; }, [onDraft]);
  useEffect(() => () => session.current?.stop(), []); // hang up when leaving the page

  function open(sound: boolean) {
    session.current?.stop();
    let phaseNow: VoicePhase = "connecting";
    let hangUp = false; // the draft is ready: let the last sentence finish, then hang up
    const speakLast = (r: VoiceExtras["readback"]) => {
      if (r) s.readBack(r);
      if (phaseNow === "speaking") hangUp = true;
      else s.stop();
    };
    const s: VoiceSession = new VoiceSession(lang, {
      onPhase: (p) => {
        phaseNow = p;
        setPhase(p);
        if (p !== "speaking") setSpeech(null);
        if (hangUp && p !== "speaking") {
          hangUp = false;
          s.stop();
        }
      },
      onTranscript: (text, final) => {
        if (!final) return setPartial(text);
        said.current = `${said.current} ${text}`.trim().slice(0, 2000);
        setWords(said.current);
        setPartial("");
      },
      onSay: () => {},
      onPlay: (text, seconds) => {
        setLine(text);
        setSpeech({ text, seconds });
      },
      onDraft: (d, extras) => {
        setReadback(extras.readback);
        speakLast(extras.readback);
        draftRef.current(d, said.current, extras.citizenName ?? "");
      },
      onLatency: () => {},
      onMode: () => {},
      // English on the server CPU backup can be too slow: point the citizen to Marathi / Hindi or typing
      onError: (kind, message) => setError(kind === "denied" ? t.micDenied
        : message === "text-only" ? (lang === "en" ? t.micEnSlow : t.micTextOnly) : t.micUnavailable),
    });
    s.setMuted(!sound);
    session.current = s;
    return { s, speakLast };
  }

  async function start() {
    said.current = "";
    setWords("");
    setPartial("");
    setError(null);
    setLine(null);
    setReadback(null);
    await open(!muted).s.start();
  }

  return {
    supported, phase, line, speech, words, partial, error, muted, readback, start,
    readAgain: () => open(true).speakLast(readback),
    active: phase === "connecting" || phase === "listening" || phase === "thinking" || phase === "speaking",
    done: () => session.current?.end(),
    stop: () => session.current?.stop(),
    toggleSound: () => {
      session.current?.setMuted(!muted);
      setMuted(!muted);
    },
  };
}
