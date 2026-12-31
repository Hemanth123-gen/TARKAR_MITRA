/**
 * Client side of the voice WebSocket (contract: /api/v1/voice/session?lang=mr|hi|en).
 *
 * Client -> server: binary 20 ms frames of 16 kHz mono PCM16 LE (640 bytes);
 *                   JSON {"type":"end"} | {"type":"stop"} | {"type":"barge_in"}.
 * Server -> client: JSON ready | vad | transcript | say | draft | latency | mode | error.
 */
import type { Lang } from "@/lib/i18n";
import type { Draft, VoiceExtras } from "@/types/api";

export type VoiceMode = "gpu" | "cpu-backup" | "text-only";
export type VoicePhase = "idle" | "connecting" | "listening" | "thinking" | "speaking" | "closed";

export type ServerMessage =
  | { type: "ready"; session_id: string; lang: string }
  | { type: "vad"; speaking: boolean }
  | { type: "transcript"; text: string; final: boolean }
  | { type: "say"; text: string; audio_url: string | null; audio_b64: string | null }
  | { type: "draft"; draft: Draft; citizen_name?: string | null; readback?: VoiceExtras["readback"] }
  | { type: "latency"; end_of_speech_to_first_audio_ms: number }
  | { type: "mode"; value: VoiceMode }
  | { type: "error"; message: string };

export interface VoiceCallbacks {
  onPhase(phase: VoicePhase): void;
  onTranscript(text: string, final: boolean): void;
  onSay(text: string): void;
  /** This reply starts to sound now; `seconds` is the length of the clip (the officer's lips follow it). */
  onPlay?(text: string, seconds: number): void;
  onDraft(draft: Draft, extras: VoiceExtras): void;
  onLatency(ms: number): void;
  onMode(mode: VoiceMode): void;
  /** kind: "denied" (mic permission), "unavailable" (socket/browser), "server" (error frame) */
  onError(kind: "denied" | "unavailable" | "server", message?: string): void;
}

// Talking over the officer (barge-in). The microphone also hears the officer's own voice from the speaker and the
// room noise; measured 29 Dec a fixed 0.04 level for 80 ms cut the officer off mid-sentence again and again.
// Now: the first 0.7 s of each reply measures how loud the echo is here; the citizen must then be clearly louder
// (3x the echo, at least 0.12) for about 0.3 s.
const ECHO_LEARN_MS = 700; // clips start with 0.2-0.35 s of silence; learn the echo of real speech, not of that silence
const BARGE_IN_MIN_RMS = 0.12;
const BARGE_IN_ECHO_FACTOR = 3;
const BARGE_IN_FRAMES = 15; // 15 x 20 ms = 0.3 s of real speech
const CONNECT_TIMEOUT_MS = 8000;

export function voiceSupported(): boolean {
  return typeof window !== "undefined" && typeof WebSocket !== "undefined" &&
    !!navigator.mediaDevices?.getUserMedia && typeof AudioWorkletNode !== "undefined";
}

function isServerMessage(x: unknown): x is ServerMessage {
  return !!x && typeof x === "object" && typeof (x as { type?: unknown }).type === "string";
}

/** Only play audio from our own origin (relative URL or same host). */
function safeAudioUrl(url: string): string | null {
  try {
    const u = new URL(url, window.location.href);
    return u.origin === window.location.origin ? u.href : null;
  } catch {
    return null;
  }
}

export class VoiceSession {
  private ws: WebSocket | null = null;
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private node: AudioWorkletNode | null = null;
  private audio: HTMLAudioElement | null = null;
  private blobUrl: string | null = null;
  /** Replies arrive back to back (e.g. a short "ack" clip, then the next question): play them in order. */
  private queue: { url: string | null; b64: string | null; text: string }[] = [];
  private muted = false;
  private loudFrames = 0;
  private playStartedAt = 0;
  private echoLevels: number[] = [];
  private phase: VoicePhase = "idle";
  private finished = false;
  private gotDraft = false;
  private waiting = false; // the officer said "please wait": the draft comes next, not the citizen's turn

  constructor(private lang: Lang, private cb: VoiceCallbacks) {}

  private setPhase(p: VoicePhase) {
    this.phase = p;
    this.cb.onPhase(p);
  }

  /** Ask for the microphone (only now, after the citizen tapped the mic), then open the socket. */
  async start(): Promise<void> {
    if (!voiceSupported()) {
      this.cb.onError("unavailable");
      return;
    }
    this.setPhase("connecting");
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
      });
    } catch (err) {
      const name = err instanceof DOMException ? err.name : "";
      this.cleanup();
      this.setPhase("idle");
      this.cb.onError(name === "NotAllowedError" || name === "SecurityError" ? "denied" : "unavailable");
      return;
    }
    try {
      await this.openSocket();
      if (this.finished) return; // e.g. the server said "text-only" right away; already reported
      await this.startCapture();
      if (!this.finished && !this.audio) this.setPhase("listening"); // the greeting may already be playing
    } catch {
      if (this.finished) return;
      this.cleanup();
      this.setPhase("idle");
      this.cb.onError("unavailable");
    }
  }

  private openSocket(): Promise<void> {
    return new Promise((resolve, reject) => {
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      const url = `${proto}://${window.location.host}/api/v1/voice/session?lang=${this.lang}`;
      const ws = new WebSocket(url);
      ws.binaryType = "arraybuffer";
      this.ws = ws;
      let opened = false;
      const timer = setTimeout(() => {
        if (!opened) {
          ws.close();
          reject(new Error("timeout"));
        }
      }, CONNECT_TIMEOUT_MS);
      ws.onopen = () => {
        opened = true;
        clearTimeout(timer);
        resolve();
      };
      ws.onerror = () => {
        if (!opened) {
          clearTimeout(timer);
          reject(new Error("socket"));
        }
      };
      ws.onclose = () => {
        clearTimeout(timer);
        if (!opened) {
          reject(new Error("closed"));
          return;
        }
        const unexpected = !this.finished && !this.gotDraft;
        this.cleanup();
        this.setPhase("closed");
        if (unexpected) this.cb.onError("unavailable");
      };
      ws.onmessage = (ev) => {
        if (typeof ev.data !== "string") return;
        let msg: unknown;
        try {
          msg = JSON.parse(ev.data);
        } catch {
          return;
        }
        if (isServerMessage(msg)) this.handle(msg);
      };
    });
  }

  private async startCapture(): Promise<void> {
    if (!this.stream) throw new Error("no stream");
    const Ctx = window.AudioContext;
    this.ctx = new Ctx({ latencyHint: "interactive" });
    await this.ctx.audioWorklet.addModule("/worklets/pcm16-worklet.js");
    const source = this.ctx.createMediaStreamSource(this.stream);
    this.node = new AudioWorkletNode(this.ctx, "pcm16-downsampler", { numberOfInputs: 1, numberOfOutputs: 0 });
    this.node.port.onmessage = (ev: MessageEvent<{ pcm: ArrayBuffer; rms: number }>) => {
      const { pcm, rms } = ev.data;
      if (this.isPlaying()) {
        // local barge-in: the citizen clearly talks over our audio -> stop playback and tell the server
        if (performance.now() - this.playStartedAt < ECHO_LEARN_MS) {
          this.echoLevels.push(rms);
          this.loudFrames = 0;
        } else {
          const sorted = [...this.echoLevels].sort((a, b) => a - b);
          const echo = sorted.length ? sorted[Math.floor(sorted.length * 0.9)] : 0;
          const limit = Math.max(BARGE_IN_MIN_RMS, echo * BARGE_IN_ECHO_FACTOR);
          this.loudFrames = rms > limit ? this.loudFrames + 1 : Math.max(0, this.loudFrames - 2);
          if (this.loudFrames >= BARGE_IN_FRAMES) {
            this.loudFrames = 0;
            this.bargeIn();
          }
        }
      }
      if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(pcm);
    };
    source.connect(this.node);
    if (this.ctx.state === "suspended") await this.ctx.resume();
  }

  private handle(msg: ServerMessage) {
    switch (msg.type) {
      case "ready":
        break;
      case "vad":
        // the server hears speech; while our audio plays that may be the echo, so only the local check above
        // can interrupt the officer
        if (msg.speaking && !this.isPlaying()) this.setPhase("listening");
        break;
      case "transcript":
        this.cb.onTranscript(String(msg.text ?? "").slice(0, 2000), !!msg.final);
        if (msg.final && this.phase === "listening") this.setPhase("thinking");
        break;
      case "say":
        this.waiting = !!msg.audio_url?.includes("/please_wait.");
        this.cb.onSay(String(msg.text ?? ""));
        this.play(msg.audio_url, msg.audio_b64, String(msg.text ?? ""));
        break;
      case "draft":
        this.gotDraft = true;
        this.cb.onDraft(msg.draft, {
          citizenName: typeof msg.citizen_name === "string" ? msg.citizen_name.slice(0, 80) : null,
          readback: msg.readback && typeof msg.readback.text === "string" ? msg.readback : null,
        });
        break;
      case "latency":
        if (typeof msg.end_of_speech_to_first_audio_ms === "number") this.cb.onLatency(msg.end_of_speech_to_first_audio_ms);
        break;
      case "mode":
        this.cb.onMode(msg.value);
        if (msg.value === "text-only") {
          this.cb.onError("unavailable", "text-only");
          this.stop();
        }
        break;
      case "error":
        this.cb.onError("server", String(msg.message ?? "").slice(0, 300));
        break;
    }
  }

  private isPlaying(): boolean {
    return !!this.audio && !this.audio.paused && !this.audio.ended;
  }

  /** Sound of the replies on or off; the text stays on the screen. */
  setMuted(muted: boolean) {
    this.muted = muted;
    if (this.audio) this.audio.muted = muted;
  }

  private play(url: string | null, b64: string | null, text: string) {
    if (this.audio) {  // something is loading or playing: wait for it to end
      this.queue.push({ url, b64, text });
      return;
    }
    this.releaseAudio();
    let src: string | null = null;
    if (b64) {
      try {
        const bin = atob(b64);
        const bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        this.blobUrl = URL.createObjectURL(new Blob([bytes], { type: "audio/wav" }));
        src = this.blobUrl;
      } catch {
        src = null;
      }
    } else if (url) {
      src = safeAudioUrl(url);
    }
    if (!src) {
      this.cb.onPlay?.(text, 0); // no clip: the text is still shown
      return;
    }
    const audio = new Audio(src);
    audio.muted = this.muted;
    this.audio = audio;
    audio.onplaying = () => {
      if (this.audio !== audio) return;
      this.playStartedAt = performance.now();
      this.echoLevels = [];
      this.loudFrames = 0;
      this.send({ type: "playing", on: true }); // sound heard now is our own voice unless the citizen barges in
      this.cb.onPlay?.(text, Number.isFinite(audio.duration) ? audio.duration : text.length * 0.08);
    };
    audio.onended = () => {
      if (this.audio !== audio) return;
      this.releaseAudio();
      const next = this.queue.shift();
      if (next) this.play(next.url, next.b64, next.text);
      else {
        this.send({ type: "playing", on: false });
        if (!this.finished) this.setPhase(this.waiting ? "thinking" : "listening");
      }
    };
    audio.onerror = () => audio.onended?.call(audio, new Event("ended")); // a missing clip must not block the next reply
    this.setPhase("speaking");
    audio.play().catch(() => {
      if (this.audio !== audio) return;
      this.releaseAudio();
      const next = this.queue.shift();
      if (next) this.play(next.url, next.b64, next.text);
      else this.setPhase("listening");
    });
  }

  /** The conversation is over: close the microphone and the line, then read the draft aloud (after what is still playing). */
  readBack(readback: NonNullable<VoiceExtras["readback"]>) {
    this.closeLine();
    this.waiting = false;
    this.play(readback.fallback_url, readback.audio_b64, readback.text);
  }

  /** Stop everything we are saying now and drop queued replies (barge-in, hang-up). */
  private stopPlayback() {
    const was = !!this.audio;
    this.queue = [];
    this.releaseAudio();
    if (was) this.send({ type: "playing", on: false });
  }

  private releaseAudio() {
    if (this.audio) {
      this.audio.onended = null;
      this.audio.onerror = null;
      this.audio.onplaying = null;
      this.audio.pause();
      this.audio.removeAttribute("src");
      this.audio.load();
      this.audio = null;
    }
    if (this.blobUrl) {
      URL.revokeObjectURL(this.blobUrl);
      this.blobUrl = null;
    }
  }

  /** Citizen interrupted: stop local audio immediately, then tell the server. */
  bargeIn() {
    this.queue = [];
    this.releaseAudio();
    this.send({ type: "barge_in" }); // the server keeps this speech as the citizen's turn
    this.setPhase("listening");
  }

  /** Citizen pressed "Done speaking". */
  end() {
    this.stopPlayback();
    this.send({ type: "end" });
    this.setPhase("thinking");
  }

  /** Hang up. */
  stop() {
    this.finished = true;
    this.send({ type: "stop" });
    try {
      this.ws?.close(1000);
    } catch {
      /* already closed */
    }
    this.cleanup();
    this.setPhase("idle");
  }

  private send(obj: object) {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(obj));
  }

  private cleanup() {
    this.stopPlayback();
    this.closeLine();
  }

  private closeLine() {
    if (this.node) {
      this.node.port.onmessage = null;
      this.node.disconnect();
      this.node = null;
    }
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    if (this.ctx && this.ctx.state !== "closed") void this.ctx.close();
    this.ctx = null;
    if (this.ws) {
      this.ws.onmessage = null;
      this.ws.onclose = null;
      this.ws.onerror = null;
      if (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING) {
        try {
          this.ws.close(1000);
        } catch {
          /* ignore */
        }
      }
      this.ws = null;
    }
  }
}
