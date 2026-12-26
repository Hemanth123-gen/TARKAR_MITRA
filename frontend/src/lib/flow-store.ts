/**
 * Hands the AI draft and the submission result from one citizen screen to the next.
 * Memory only (lost on reload, by design: nothing about a complaint is stored in the browser).
 */
import type { Draft, GrievanceCreated } from "@/types/api";
import type { Lang } from "@/lib/i18n";

interface Flow {
  draft: Draft | null;
  draftLang: Lang | null;
  channel: "TEXT" | "VOICE";
  created: GrievanceCreated | null;
}

const flow: Flow = { draft: null, draftLang: null, channel: "TEXT", created: null };

export function setDraft(draft: Draft, lang: Lang, channel: "TEXT" | "VOICE" = "TEXT") {
  flow.draft = draft;
  flow.draftLang = lang;
  flow.channel = channel;
  flow.created = null;
}
export function getDraft(): Draft | null {
  return flow.draft;
}
export function setCreated(created: GrievanceCreated) {
  flow.created = created;
  flow.draft = null;
}
export function getCreated(): GrievanceCreated | null {
  return flow.created;
}
