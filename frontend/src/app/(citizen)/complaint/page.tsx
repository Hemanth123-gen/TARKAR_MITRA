"use client";
import Link from "next/link";
import DraftReview from "@/components/complaints/DraftReview";
import { useFlowDraft } from "@/hooks/useFlow";
import { useI18n } from "@/hooks/useI18n";

export default function ComplaintPage() {
  const { t } = useI18n();
  const draft = useFlowDraft();
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold text-brand-800">{t.reviewTitle}</h1>
      {draft ? (
        <DraftReview key={draft.draft_id} draft={draft} />
      ) : (
        <div className="card space-y-3">
          <p>{t.draftExpired}</p>
          <Link href="/chat" className="btn-primary">{t.fileComplaint}</Link>
        </div>
      )}
    </div>
  );
}
