"use client";

export default function ErrorBox({ message, onRetry, retryLabel }: {
  message: string; onRetry?: () => void; retryLabel?: string;
}) {
  return (
    <div role="alert" className="rounded-lg border-2 border-red-700 bg-red-50 p-4 text-red-900">
      <p className="font-semibold">{message}</p>
      {onRetry && (
        <button type="button" className="btn-secondary btn-sm mt-3" onClick={onRetry}>
          {retryLabel ?? "Try again"}
        </button>
      )}
    </div>
  );
}
