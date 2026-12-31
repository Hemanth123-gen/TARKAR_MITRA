"use client";
import { useI18n } from "@/hooks/useI18n";

export default function OfflineText() {
  const { t } = useI18n();
  return (
    <div className="card space-y-3">
      <h1 className="text-2xl font-bold">{t.offlineTitle}</h1>
      <p>{t.offlineText}</p>
      <button type="button" className="btn-primary" onClick={() => window.location.reload()}>{t.retry}</button>
    </div>
  );
}
