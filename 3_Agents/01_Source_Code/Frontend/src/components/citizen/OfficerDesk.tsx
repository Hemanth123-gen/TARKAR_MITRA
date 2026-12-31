"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import DraftLetter from "@/components/citizen/DraftLetter";
import MyComplaints from "@/components/citizen/MyComplaints";
import Receipt from "@/components/citizen/Receipt";
import ErrorBox from "@/components/shared/ErrorBox";
import Icon from "@/components/site/Icon";
import OfficerPhoto from "@/components/site/OfficerPhoto";
import { useVoice } from "@/hooks/useVoice";
import { citizenError } from "@/lib/errors";
import { calmMotion, wait } from "@/lib/motion";
import { clearPending, clearUnfinished, loadPending, loadUnfinished, saveUnfinished, sendPending, type Unfinished } from "@/lib/pending-submit";
import { chooseProblem, chosenProblem, type Problem } from "@/lib/problems";
import { useSite, type SiteKey } from "@/lib/site-text";
import type { OfficerMode } from "@/lib/voice-rays";
import { createDraft } from "@/services/complaint.service";
import type { VoicePhase } from "@/services/voice.service";
import type { Draft, GrievanceCreated } from "@/types/api";

const MODE: Record<VoicePhase, OfficerMode> = { idle: "", closed: "", connecting: "think", listening: "listen", thinking: "think", speaking: "speak" };
type Paper = { kind: "draft"; draft: Draft; words: string; name: string; spoken: boolean } | { kind: "receipt"; created: GrievanceCreated };

/** The letter grows out of the envelope in the corner: small and folded first, then open. */
function unfold(envelope: DOMRect, letter: DOMRect): Keyframe[] {
  const x = envelope.x + envelope.width / 2 - letter.x - letter.width / 2;
  const y = envelope.y + envelope.height / 2 - letter.y - letter.height / 2;
  const small = (envelope.width * 0.8) / letter.width;
  return [
    { transform: `translate(${x}px,${y}px) scale(${small}) rotate(-4deg)`, clipPath: "inset(36% 0 36% 0 round 10px)", opacity: 0.4, offset: 0 },
    { transform: `translate(${x * 0.8}px,${y - 150}px) scale(${small * 1.5}) rotate(3deg)`, clipPath: "inset(34% 0 34% 0 round 10px)", opacity: 1, offset: 0.32 },
    { transform: "none", clipPath: "inset(33% 0 33% 0 round 10px)", opacity: 1, offset: 0.68 },
    { transform: "none", clipPath: "inset(0 0 0 0 round 20px)", opacity: 1, offset: 1 },
  ];
}

/** The citizen page: talk to the officer (or type), check the letter, send it, and see every complaint below. */
export default function OfficerDesk() {
  const { s, t, lang } = useSite();
  const [paper, setPaper] = useState<Paper | null>(null);
  const [envelope, setEnvelope] = useState<"" | "show" | "show opened">("");
  const [picked, setPicked] = useState<Problem | null>(null);
  const [text, setText] = useState("");
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<string | null>(null); // number of the newest complaint, for the list below
  const [waitLine, setWaitLine] = useState<string | null>(null); // what the officer says while the letter is written
  const [askedWhat, setAskedWhat] = useState(false); // "what exactly is the problem?" was asked for this complaint
  const [resume, setResume] = useState<Unfinished | null>(null); // Extension 05: unfinished report on this phone
  const [resending, setResending] = useState(false); // Extension 05: a confirmed letter waits for the network
  const waitAudio = useRef<HTMLAudioElement | null>(null);
  const alive = useRef(true);
  const env = useRef<HTMLDivElement>(null);
  const letter = useRef<HTMLElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const list = useRef<HTMLDivElement>(null);

  useEffect(() => {
    alive.current = true;
    const timer = setTimeout(() => {
      setPicked(chosenProblem());
      if (loadPending()) setResending(true);
      else setResume(loadUnfinished());
    }, 0);
    return () => {
      alive.current = false;
      clearTimeout(timer);
      waitAudio.current?.pause();
    };
  }, []);

  // Extension 05: a letter confirmed while offline (page reloaded since): send it when the network is back
  useEffect(() => {
    if (!resending) return;
    let live = true;
    const tryAgain = () => {
      void sendPending().then((r) => {
        if (!live || r === "wait") return;
        setResending(false);
        if (r && r !== "gone") { setSent(r.grievance_id); setPaper({ kind: "receipt", created: r }); } // one ticket
        else setResume(loadUnfinished());
      });
    };
    tryAgain();
    window.addEventListener("online", tryAgain);
    const timer = setInterval(tryAgain, 15000);
    return () => { live = false; window.removeEventListener("online", tryAgain); clearInterval(timer); };
  }, [resending]);

  /** Typed complaint: the AI needs a few seconds for the letter. The officer says "please wait" at once (the same
   *  recorded clip as on the voice line), then "almost ready" if it is still being written. Returns "stop". */
  function coverWait(): () => void {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const say = (clip: "please_wait" | "almost_ready", line: SiteKey, next?: () => void) => {
      setWaitLine(s(line));
      const later = (ms: number) => { if (next) timer = setTimeout(() => { if (!stopped) next(); }, ms); };
      if (voice.muted) return later(4000);
      const audio = new Audio(`/api/v1/voice/audio/${lang}/${clip}.wav`);
      waitAudio.current = audio;
      audio.onended = () => later(1500);
      audio.play().catch(() => later(4000)); // no sound allowed: the words still change on screen
    };
    say("please_wait", "waitW", () => say("almost_ready", "waitA"));
    return () => { stopped = true; clearTimeout(timer); }; // a sentence already playing ends by itself
  }

  const showDraft = useCallback(async (draft: Draft, words: string, name = "", spoken = false) => {
    const calm = calmMotion();
    setError(null);
    if (!calm) {
      setEnvelope("show");
      await wait(380);
      setEnvelope("show opened");
      await wait(360);
    }
    if (!alive.current) return;
    setResume(null);
    saveUnfinished({ text: words, draft, words, name }); // Extension 05: the letter can be finished later
    flushSync(() => setPaper({ kind: "draft", draft, words, name, spoken }));
    const sheet = letter.current;
    if (!sheet) return;
    if (window.innerWidth <= 820) sheet.scrollIntoView({ block: "start", behavior: calm ? "instant" : "smooth" });
    if (!calm && env.current) {
      await sheet.animate(unfold(env.current.getBoundingClientRect(), sheet.getBoundingClientRect()), { duration: 1000, easing: "cubic-bezier(.22,1,.36,1)" }).finished;
    }
    if (alive.current) document.getElementById("letter-title")?.focus({ preventScroll: true });
  }, []);
  const voice = useVoice(useCallback((d, w, n) => { void showDraft(d, w, n, true); }, [showDraft]));

  /** Fold the letter back into the envelope. */
  async function putAway() {
    if (letter.current && env.current && !calmMotion()) {
      await letter.current.animate(unfold(env.current.getBoundingClientRect(), letter.current.getBoundingClientRect()),
        { duration: 800, easing: "cubic-bezier(.5,0,.3,1)", direction: "reverse" }).finished;
    }
    flushSync(() => setPaper(null));
    setEnvelope((e) => (e ? "show" : ""));
    await wait(calmMotion() ? 0 : 340);
  }

  async function cancel() {
    voice.stop();
    await putAway();
    setEnvelope("");
  }

  async function onSent(created: GrievanceCreated) {
    clearUnfinished();
    clearPending();
    voice.stop();
    chooseProblem(null);
    setPicked(null);
    setText("");
    setTried(false);
    setAskedWhat(false);
    await putAway();
    if (!alive.current) return;
    if (env.current && list.current && !calmMotion()) { // the envelope flies down to "My complaints"
      const a = env.current.getBoundingClientRect(), b = list.current.getBoundingClientRect();
      await env.current.animate([
        { transform: "none", opacity: 1 }, { transform: "translateY(-26px) rotate(-5deg)", opacity: 1, offset: 0.3 },
        { transform: `translate(${b.x + 60 - a.x}px,${Math.min(b.y - a.y, window.innerHeight)}px) scale(.4) rotate(-14deg)`, opacity: 0.2 },
      ], { duration: 900, easing: "cubic-bezier(.6,0,.4,1)" }).finished;
    }
    if (!alive.current) return;
    setEnvelope("");
    setSent(created.grievance_id);
    flushSync(() => setPaper({ kind: "receipt", created }));
    letter.current?.scrollIntoView({ block: "nearest", behavior: calmMotion() ? "instant" : "smooth" });
    document.getElementById("receipt-title")?.focus({ preventScroll: true });
  }

  function continueUnfinished(u: Unfinished) {
    setResume(null);
    setText(u.text);
    if (u.draft) void showDraft(u.draft, u.words ?? u.text, u.name ?? "");
    else box.current?.focus();
  }

  const typed = text.trim();
  async function submitText() {
    setTried(true);
    if (typed.length < 10) {
      box.current?.focus();
      return;
    }
    voice.stop();
    setBusy(true);
    setError(null);
    const stopWait = coverWait();
    try {
      const draft = await createDraft(typed, lang, "TEXT");
      stopWait();
      if (!alive.current) return;
      if (draft.needs_detail && !askedWhat) {
        // "I have a problem, please help": no letter yet. Ask what exactly is wrong (same clip as the voice line);
        // the typed words stay, the citizen adds the problem and sends again. Asked once: the second time the
        // letter opens and the citizen must choose the category themselves.
        setAskedWhat(true);
        if (!voice.muted) new Audio(`/api/v1/voice/audio/${lang}/ask_problem.wav`).play().catch(() => undefined);
        box.current?.focus();
        return;
      }
      await showDraft(draft, typed);
    } catch (err) {
      stopWait();
      setError(citizenError(err, t));
    } finally {
      setBusy(false);
      setWaitLine(null); // kept until the letter is open: no flash of the greeting in between
    }
  }

  const mode: OfficerMode = busy ? "think" : MODE[voice.phase];
  const status = busy ? t.preparing : voice.phase === "connecting" ? t.micConnecting
    : s(mode === "speak" ? "sSpeak" : mode === "listen" ? "sListen" : mode === "think" ? "sThink" : "sIdle");
  const created = paper?.kind === "receipt" ? paper.created : null;
  const says = created ? (created.status === "HUMAN_REVIEW" ? t.msgReview : created.status === "SUBMITTED" ? t.msgReceived : t.msgSent)
    : paper ? s("o2") : busy && waitLine ? waitLine : voice.active && voice.line ? voice.line
    : askedWhat ? s("askWhat") : s("hello");
  const readback = paper?.kind === "draft" && paper.spoken ? voice.readback : null; // text too, for people who cannot hear well
  const heard = voice.partial || voice.words;

  return (
    <>
      <section className={`talk${paper ? " has" : ""}`} id="talk">
        <div className="town" aria-hidden="true" />
        <div className="w">
          <div className="who"><OfficerPhoto mode={mode} speech={voice.speech} /></div>
          <div className="say">
            <p className={`stt ${mode}`} role="status"><i /><span>{status}</span></p>
            <h1 aria-live="polite">{says}</h1>
            {!paper && <p className="cap">{heard ? `${s("you")}: ${heard}` : voice.active ? "" : s("helloP")}</p>}
            {readback && (
              <>
                <p className="cap">{readback.text}</p>
                <div className="act"><button className="bt gh" type="button" onClick={voice.readAgain}><Icon name="snd" /><span>{t.listenAgain}</span></button></div>
              </>
            )}
            {!paper && picked && <p className="picked">{s("chose")}: {s(`p_${picked}`)}</p>}
            {voice.error && !paper && <p role="alert" className="warn mt-3">{voice.error}</p>}
            {!paper && (
              <div className="act">
                {voice.active ? (
                  <>
                    <button className="bt big" type="button" onClick={voice.done} disabled={voice.phase !== "listening" && voice.phase !== "speaking"}><Icon name="ok" /><span>{t.micStop}</span></button>
                    <button className="ib" type="button" aria-label={t.micHangUp} title={t.micHangUp} onClick={voice.stop}><Icon name="stop" /></button>
                  </>
                ) : (
                  <button className="bt big" type="button" disabled={busy || !voice.supported} onClick={() => { setPaper(null); void voice.start(); }}><Icon name="mic" /><span>{s("start")}</span></button>
                )}
                <button className="ib" type="button" aria-label={s("snd")} aria-pressed={!voice.muted} title={s("snd")} onClick={voice.toggleSound}><Icon name={voice.muted ? "mute" : "snd"} /></button>
              </div>
            )}
            {resending && !paper && <p role="status" className="warn mt-3">{t.sendingSaved} {t.sendLater}</p>}
            {resume && !paper && !text && !resending && (
              <div className="warn mt-3" role="status">
                <p>{t.resumeTitle.replace("{date}", new Date(resume.at).toLocaleString(lang === "en" ? "en-IN" : `${lang}-IN`, { dateStyle: "medium", timeStyle: "short" }))}</p>
                <div className="act">
                  <button type="button" className="bt" onClick={() => continueUnfinished(resume)}>{t.resumeGo}</button>
                  <button type="button" className="bt gh" onClick={() => { clearUnfinished(); setResume(null); }}>{t.resumeDrop}</button>
                </div>
              </div>
            )}
            {!paper && !voice.active && (
              <form className="typed" noValidate onSubmit={(e) => { e.preventDefault(); if (!busy) void submitText(); }}>
                <label htmlFor="complaint">{s("orType")}</label>
                <textarea id="complaint" ref={box} value={text} maxLength={2000} placeholder={t.complaintPlaceholder} disabled={busy}
                          aria-invalid={tried && typed.length < 10} aria-describedby="complaint-hint" onChange={(e) => { setText(e.target.value); saveUnfinished({ text: e.target.value }); }} />
                {voice.words && !text && <button type="button" className="bt gh" onClick={() => setText(voice.words)}>{t.useTranscript}</button>}
                {error && <ErrorBox message={error} onRetry={() => void submitText()} retryLabel={t.retry} />}
                <div className="hint">
                  <span id="complaint-hint" className={tried && typed.length < 10 ? "hint bad" : ""}>{t.minChars}</span>
                  <button className="bt" type="submit" disabled={busy}>{busy ? t.loading : s("sendT")}</button>
                </div>
              </form>
            )}
          </div>
          <div ref={env} className={`env ${envelope}`} aria-hidden="true"><i className="bk" /><i className="flap" /><i className="fr1" /></div>
          {paper && (
            <section ref={letter} className="letter" aria-label={s("dT")}>
              {paper.kind === "draft"
                ? <DraftLetter key={paper.draft.draft_id} draft={paper.draft} words={paper.words} spokenName={paper.name} onSent={(c) => void onSent(c)} onCancel={() => void cancel()} onExpired={() => void cancel()} />
                : <Receipt created={paper.created} onAgain={() => setPaper(null)} />}
            </section>
          )}
        </div>
      </section>
      <div ref={list}><MyComplaints newest={sent} /></div>
    </>
  );
}
