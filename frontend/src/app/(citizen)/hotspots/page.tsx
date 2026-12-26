"use client";
import BarChart from "@/components/dashboard/BarChart";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import { useI18n } from "@/hooks/useI18n";
import { useLoad } from "@/hooks/useLoad";
import { citizenError } from "@/lib/errors";
import { api, ApiError } from "@/services/api";

interface Hotspots { note: string; talukas: { taluka: string; open: number; top: { category: string; open: number }[] }[] }

/** Public aggregated counts (feature flag "public_hotspot_map"; the API answers 404 while it is off). */
export default function HotspotsPage() {
  const { t } = useI18n();
  const { data, error, loading, reload } = useLoad(() => api<Hotspots>("/public/hotspots"));
  const off = error instanceof ApiError && error.status === 404;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold text-brand-800">{t.hotspotsTitle}</h1>
      <p className="text-sm text-muted">{t.hotspotsNote}</p>
      {loading && !data && <Spinner label={t.loading} />}
      {off && <p className="card">{t.hotspotsOff}</p>}
      {error && !off && !data ? <ErrorBox message={citizenError(error, t)} onRetry={reload} retryLabel={t.retry} /> : null}
      {data && (
        <>
          <BarChart title={t.hotspotsTitle} data={data.talukas.map((x) => ({ label: x.taluka, value: x.open }))} />
          <ul className="space-y-2">
            {data.talukas.map((x) => (
              <li key={x.taluka} className="card">
                <p className="font-bold">{x.taluka}: {x.open} {t.openCount}</p>
                <p className="text-sm" lang="en">{x.top.map((c) => `${c.category} (${c.open})`).join(", ")}</p>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
