"use client";
import TrackingView from "@/components/citizen/TrackingView";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import { useI18n } from "@/hooks/useI18n";
import { useLoad } from "@/hooks/useLoad";
import { citizenError } from "@/lib/errors";
import { ApiError } from "@/services/api";
import { trackByToken } from "@/services/complaint.service";

export default function TokenTracker({ token }: { token: string }) {
  const { t } = useI18n();
  const { data: view, error, loading, reload } = useLoad(() => trackByToken(token), token);
  const message = error ? (error instanceof ApiError && error.status === 404 ? t.linkInvalid : citizenError(error, t)) : null;

  if (loading && !view) return <Spinner label={t.loading} />;
  if (message && !view) return <ErrorBox message={message} onRetry={reload} retryLabel={t.retry} />;
  if (!view) return null;
  return (
    <div className="space-y-3">
      {message && <ErrorBox message={message} />}
      <TrackingView view={view} proof={{ token }} onChanged={reload} />
      <button type="button" className="btn-ghost" onClick={reload} disabled={loading}>↻ {t.refresh}</button>
    </div>
  );
}
