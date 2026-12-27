/**
 * Hands the AI draft and the submission result from one citizen screen to the next.
 * Memory only (lost on reload, by design: nothing about a complaint is stored in the browser).
 */
import type { Draft, GrievanceCreated, VoiceExtras } from "@/types/api";
import type { Lang } from "@/lib/i18n";

interface Flow {
  draft: Draft | null;
  draftLang: Lang | null;
  channel: "TEXT" | "VOICE";
  created: GrievanceCreated | null;
  voice: VoiceExtras | null;
}

const flow: Flow = { draft: null, draftLang: null, channel: "TEXT", created: null, voice: null };

export function setDraft(draft: Draft, lang: Lang, channel: "TEXT" | "VOICE" = "TEXT",
                         voice: VoiceExtras | null = null) {
  flow.draft = draft;
  flow.voice = voice;
  flow.draftLang = lang;
  flow.channel = channel;
  flow.created = null;
}
export function getDraft(): Draft | null {
  return flow.draft;
}
/** Voice-only extras for the current draft (spoken name, read-back), or null for a typed complaint. */
export function getVoiceExtras(): VoiceExtras | null {
  return flow.draft ? flow.voice : null;
}
export function setCreated(created: GrievanceCreated) {
  flow.created = created;
  flow.draft = null;
  flow.voice = null;
}
export function getCreated(): GrievanceCreated | null {
  return flow.created;
}
