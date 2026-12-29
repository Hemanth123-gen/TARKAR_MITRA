"""Intake Agent: turns the citizen's words into a structured draft for the citizen to CONFIRM.

The draft is advice only and is labelled "AI-generated, please check". If the LLM is unavailable,
the draft falls back to the closest past cases (RAG prior) with confidence 0, so OPA sends it to humans.
"""
from __future__ import annotations

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.intake import gloss, guardrails, prompts, service
from app.agents.intake.schemas import MAX_OTHER_ISSUES, IntakeDraft, OtherIssue, scan_danger_words
from app.agents.result import AgentResult
from app.core import fields
from app.core import talukas as taluka_names
from app.services import inference_gateway
from app.services.identity_masking import mask_text


async def run(db: AsyncSession, *, draft_id: str, text: str, language: str,
              rag_prior_category: str | None) -> AgentResult:
    ref = await service.load_reference(db)
    # The LLM only ever sees masked text (no phone numbers / Aadhaar / e-mails).
    masked = mask_text(text)
    keyword_danger = scan_danger_words(text)
    try:
        # English meaning added in front of key Marathi/Hindi words (model input only; see gloss.py)
        answer = await inference_gateway.generate_json(ref["system"],
                                                       prompts.user_message(gloss.annotate(masked), language),
                                                       ref["schema"])
        raw = dict(answer.data)
        if raw.get("taluka") == "UNKNOWN":
            raw["taluka"] = None
        raw["locality"] = raw.get("locality") or None
        raw["problem_since"] = fields.clean_since(raw.get("problem_since"))  # "3 days", never a whole sentence
        extra = raw.pop("other_issues", None) or []
        draft = IntakeDraft(**raw)
        draft.other_issues = _valid_other_issues(extra)
        if draft.category_id not in ref["category_ids"]:
            raise ValueError("category outside the 30 official IDs")
        model, fallback, via = answer.model, False, answer.endpoint
    except (inference_gateway.InferenceUnavailable, ValidationError, ValueError, TypeError):
        draft = IntakeDraft(category_id=rag_prior_category or ref["category_ids"][0], summary_en="",
                            severity=3, urgency=3, people_affected=1, sentiment="neutral",
                            missing=["place"], llm_confidence=0.0)
        model, fallback, via = None, True, None
    # Danger = our official danger groups only. A model word counts only if the CITIZEN actually wrote it
    # (grounded) and it maps to a group: "garbage"/"smell" never count, and a model that says "flood" for a
    # leaking pipe the citizen never called a flood is ignored.
    grounded = [w for w in draft.danger_words if w and w.lower() in text.lower()]
    model_groups = scan_danger_words(" ".join(grounded))
    draft.danger_words = sorted(set(keyword_danger) | set(model_groups))
    # Second lock after the prompt: no rejection, blame, liability or promises in AI-written text.
    blocked = guardrails.find_liability(draft.summary_en)
    if blocked:
        draft.summary_en = guardrails.neutral_summary(ref["category_names"].get(draft.category_id),
                                                      draft.category_id, draft.locality, draft.taluka)
    draft.other_issues, extra_blocked = _clean_other_issues(draft, ref)
    # Plain-code check of the place: if the model named a taluka the citizen did not write, but the citizen named
    # exactly one other taluka, use the citizen's (and fix the AI summaries that repeat the wrong one).
    right = taluka_names.correct(draft.taluka, text)
    if right != draft.taluka:
        wrong, draft.taluka = draft.taluka, right
        draft.summary_en = taluka_names.fix_summary(draft.summary_en, wrong, right)
        for o in draft.other_issues:
            o.summary_en = taluka_names.fix_summary(o.summary_en, wrong, right)
    if taluka_names.invented_place(draft.locality, text):
        draft.locality = None
    blocked = sorted(set(blocked) | set(extra_blocked))
    parts = f", other departments {[o.category_id for o in draft.other_issues]}" if draft.other_issues else ""
    summary = (f"Draft ready: category {draft.category_id}, severity {draft.severity}, urgency {draft.urgency}, "
               f"missing {draft.missing or 'nothing'}{parts} (via {via})" if not fallback else
               "AI unavailable: draft from similar past cases; citizen must choose the category")
    if blocked:
        summary += f"; {guardrails.RULE_ID}: AI summary replaced (blocked: {', '.join(blocked)})"
    return AgentResult(agent="intake", action="DRAFT_CREATED" if not fallback else "DRAFT_FALLBACK",
                       record_type="draft", record_id=draft_id, summary=summary,
                       confidence=draft.llm_confidence, model=model or "fallback:rag-prior",
                       rule_ids=[guardrails.RULE_ID] if blocked else [],
                       output={"draft": draft.model_dump(), "fallback": fallback, "guardrail_blocked": blocked})


def _valid_other_issues(items: list) -> list[OtherIssue]:
    """A bad extra item is dropped on its own; it never throws away the main draft."""
    out = []
    for item in items if isinstance(items, list) else []:
        try:
            out.append(OtherIssue(**item))
        except (ValidationError, TypeError):
            continue
    return out


def _clean_other_issues(draft: IntakeDraft, ref: dict) -> tuple[list[OtherIssue], list[str]]:
    """Keep only real extra problems for OTHER departments: official category, not the main one, one per
    department (the same department already gets the main ticket with the full text), non-empty summary,
    max 2. Summaries pass the same no-liability guardrail as the main summary."""
    if not draft.other_issues:
        return [], []
    depts = ref["category_departments"]
    seen = {depts.get(draft.category_id)}
    kept, blocked = [], []
    for issue in draft.other_issues:
        dept = depts.get(issue.category_id)
        if issue.category_id not in ref["category_ids"] or dept in seen or not issue.summary_en.strip():
            continue
        hits = guardrails.find_liability(issue.summary_en)
        if hits:
            blocked += hits
            issue.summary_en = guardrails.neutral_summary(ref["category_names"].get(issue.category_id),
                                                          issue.category_id, draft.locality, draft.taluka)
        seen.add(dept)
        kept.append(issue)
        if len(kept) == MAX_OTHER_ISSUES:
            break
    return kept, blocked
