"use client";
import type { ReactNode } from "react";
import ErrorBox from "@/components/shared/ErrorBox";
import Spinner from "@/components/shared/Spinner";
import { useStaffText } from "@/lib/staff-text";
import { ApiError, errorDetail } from "@/services/api";

/** Staff-side loading / error wrapper. 403/404 are shown as "not available for your role" (by design). */
export default function LoadState<T>({ data, error, loading, reload, children }: {
  data: T | null; error: unknown; loading: boolean; reload(): void; children(data: T): ReactNode;
}) {
  const { x } = useStaffText();
  if (data === null && loading) return <Spinner label={x("Loading…")} />;
  if (data === null && error) {
    if (error instanceof ApiError && (error.status === 403 || error.status === 404)) {
      return (
        <div role="alert" className="card">
          <p className="font-semibold">{x("Not available for your role, or not found.")}</p>
          <p className="text-sm text-muted">{x("The server decides what each role may see (OPA policy).")} {errorDetail(error)}</p>
        </div>
      );
    }
    return <ErrorBox message={errorDetail(error)} onRetry={reload} retryLabel={x("Try again")} />;
  }
  if (data === null) return null;
  return (
    <>
      {error ? <ErrorBox message={errorDetail(error)} onRetry={reload} retryLabel={x("Try again")} /> : null}
      {children(data)}
    </>
  );
}
